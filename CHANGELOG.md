# Novidades do FamosoZora Studio (patch notes)

Os números de versão seguem o padrão **MAIOR.MENOR.CORREÇÃO**:

- **MAIOR**: muda o jeito de usar (ex.: virou app instalável).
- **MENOR**: recurso novo.
- **CORREÇÃO**: conserto de erro ou um ajuste pequeno.

Toda versão nova aparece aqui com todas as mudanças. O GitHub também gera o instalador sozinho, em *Releases*.

## [1.34.1] - em andamento

- **"Sem Short: hoje" com Short no ar:** a tela Canal e a semana do Início só olhavam a fila deste Studio. Short postado na mão, por outro
  computador ou tirado da fila não contava. Agora os vídeos do canal também contam, os que já saíram e os agendados no YouTube. Vale para o canal
  ligado e usa os números da última atualização.
- **Data dos próximos Shorts:** o Studio não sugere mais um dia em que o canal já tem Short.

## [1.34.0] - 2026-12-30

Consertos do que você reportou pelo Studio.

**Editor de vídeo**
- **Dividir e apagar ficou simples** (issue #55): `D` divide, você clica no pedaço e aperta `Delete` (ou o botão **Excluir**). `Ctrl + Z` desfaz.
- **Cortar agora corta sempre** (issues #55 e #56): se você já tinha mantido uma sugestão ali, o corte por cima não tirava nada.
- **A roda do mouse dá zoom** no ponto em que o mouse está (issue #57). `Shift` + roda anda na linha do tempo.
- **Volume** ao lado do tempo do vídeo, com botão de tirar o som. O Studio lembra o que você deixou.
- **Cópia leve estragada** (issue #59): quando ela ficava pela metade, o player não abria e "Refazer a cópia leve" parava nas miniaturas. Agora o Studio
  percebe, refaz sozinho e diz o motivo certo. Seu vídeo original não é mexido. Se só as miniaturas falharem, a análise continua sem elas.

**Revisar os Shorts** (issues #49, #50, #51 e #52)
- `Delete` tira a linha da legenda sem perguntar, e `Ctrl + Z` traz de volta.
- Embaixo do vídeo aparece a legenda que o vídeo novo vai ter naquela hora, com o botão **Salvar e renderizar**.
- Quando a renderização termina, o vídeo da janela troca sozinho. Antes podia continuar o antigo.

**Publicação**
- **Título no formato do canal** (issue #58): "Levei o filhote pra mãe - MARIO 64 - Ep. 2".
- **Discord na descrição** dos vídeos longos (issue #53), também para quem já mudou o texto padrão. Não repete se o texto já tem um convite.
- **Episódio na fila não aparece mais como "Episódio pronto: publicar"**: a etapa Agendado fica verde, a tela diz se está na fila, enviando ou
  agendado, e o botão leva para a Publicação. Se o envio der erro, volta a pedir para publicar.
- Projeto excluído depois de publicar não atrapalha mais os avisos nem a lista (issue #59).

**Automático**
- **Postar todos** (issue #59): abre uma revisão só, com todos os vídeos prontos, em dias diferentes. Nada vai sem você confirmar.
- **Tirar da fila tem volta** (issue #59): botão **Desfazer** no aviso, ou em *Opções → Trazer de volta o que saiu da fila*.
- **Observação da série** (issue #54): no Novo vídeo, o botão **Usar esta** copia a observação do último vídeo daquela série.

## [1.33.1] - 2026-12-27

- **A aba Prontos agora se chama Automático.** Ela cuida da edição automática inteira: escolher o vídeo, conferir, acompanhar a fila e postar.
  "Prontos para postar" virou o título da lista de vídeos terminados, dentro dela. A aba também aparece na busca do Studio.
- **Novo vídeo: Série e Número do episódio são opcionais** no episódio. Sem série, o vídeo é tratado como solto. Com série e sem número, a revisão
  de publicação sugere o próximo.

## [1.33.0] - 2026-12-27

**Séries no automático** (plano em `docs/PLANO SERIES.md`; nada muda nos projetos que você já tem).

- **Novo vídeo:** uma janela só para começar episódio, melhores momentos ou retrospectiva. Você preenche, confere e clica em **Fazer tudo**; o Studio
  faz o resto e não pergunta mais nada até a tela Prontos. Do segundo episódio de uma série em diante, tudo já vem preenchido.
- **Gravação que chega sozinha na pasta** é transcrita e espera em "Falta você conferir". As outras continuam andando.
- **Menus mais limpos:** Vídeos longos tem só "Novo vídeo" e "Mais". No editor, as versões que cortam mais ficam em "Avançado". "Papo sem graça" e
  "Conferir e consertar" saíram das Opções de Prontos: agora são escolhidos em cada vídeo.

- **O Studio aprendeu a olhar a live inteira** (vem **desligado**, até ser medido numa live de verdade: `olhar_live` no `config.json`). Ele olha uma
  foto do jogo a cada 20 segundos e anota o que acontece: jogando, farm, conquista, derrota, espera, menu. Também vê quando não tinha ninguém na
  câmera (não identifica ninguém e apaga as fotos no fim) e acha "já volto" e "voltei" na fala. Para acrescentar as suas frases, crie um
  `avisos_saida.txt` na pasta de trabalho.
- **Saída, espera e farm:** com o olhar ligado, ele decide o que sairia, mas começa **só marcando**. Em Prontos aparece "Eu teria cortado 6 trechos.
  Ver", com **Certo** e **Errado**. Com 10 respostas e quase tudo certo, ele pergunta uma vez se pode cortar sozinho. Uma saída precisa de dois
  sinais ao mesmo tempo. Conquista, derrota, cena, reação e conversa boa nunca saem. Farm vira um pulo com cartão ("40 minutos minerando ferro
  depois...").
- **Nível de zoeira** nos melhores momentos e na retrospectiva: Leve, Normal ou Doido. Muda quantos zooms, memes e cenas em preto e branco entram.
- **Memes seus:** coloque imagens e vídeos de até 5 segundos nas pastas de `memes`, na pasta de trabalho. O Studio não baixa nada, e pasta vazia
  não muda nada.
- **Cortes melhores nos melhores momentos:** cada momento começa na preparação e termina depois da reação (só em vídeo pedido pela janela nova).
- **Ele aprende com você nos episódios:** devolveu dois cortes do mesmo tipo numa série, ele passa a cortar menos aquilo nela. Aparece em "O que o
  Studio aprendeu", com Desfazer.

- **Jogar calado não é mais motivo para cortar.** Cada episódio de série passa a ter uma **categoria de jogo** (plataforma, estratégia,
  minerar e plantar, terror, história), e é ela que diz o que pode sair. Em plataforma e terror, silêncio jogando e tela parada nunca saem
  sozinhos. Jogo que o Studio não conhece usa a que menos corta.
- **Episódio quase do tamanho da live não é mais tratado como erro**: ele não analisa de novo nem fica preso em "Precisa de você".
- **O corretor olha a tela** antes de dizer que um trecho está parado. Tela mexendo = não está parado, mesmo quando só o cursor anda num menu.
- **Gerar sem ter analisado** não pica mais o episódio pelas pausas da fala: o Studio analisa primeiro. Se não der, sai inteiro e avisa.
- **Morrer e tentar de novo** em plataforma, terror e história vira só sugestão. Antes, as tentativas do meio saíam sozinhas.
- **Escolher vídeo**, na tela Prontos, agora também espera você conferir. Se for um vídeo só, a janela Novo vídeo já abre com ele.

## [1.32.0] - 2026-12-27

- **Tela Prontos: agora dá para escolher o vídeo.** O botão novo **Escolher vídeo** abre a caixa do Windows: escolha uma ou mais gravações, de
  qualquer pasta, e elas entram na frente da fila. Antes, só entrava o que chegasse na pasta depois de ligar a edição automática, e a
  tela não dizia isso.
- **Tela Prontos mais clara:** vazia, ela explica como funciona em três passos e mostra qual pasta o Studio olha. O quadro "Só você pode fazer"
  virou "Para os vídeos ficarem melhores", porque nada ali é obrigatório.
- **Botão “Calendário” saiu** da janela Revisar antes de publicar (issue #48): o calendário já abre quando você clica no campo da data.
- **Repositório mais protegido contra golpe em issue** (nada muda no Studio). A regra "o Claude só lê o que o dono escreveu" agora tem
  trava de verdade: a leitura passa por um programa que esconde o texto de outras pessoas e limpa o que vier escondido. Mandar código para
  a `main`, juntar pull request e escrever em issue pedem o seu sim, e push forçado na `main` é barrado.
  Vale também quando o comando diz o repositório antes (`gh -R dono/repo issue view`), que no começo escapava da trava.
- **Segredos protegidos:** o Claude não abre `.env`, chaves nem o cofre do canal, nem pelo terminal, e o Git ignora esses arquivos.
- **O robô que monta o instalador** só recebe permissão de escrita na hora de publicar, usa peças com versão travada e não roda código
  enviado por estranhos.

## [1.31.5] - 2026-12-26

- **Vídeos longos sem a playlist inteira** (issue #46). Ao criar melhores momentos ou uma retrospectiva, os episódios usados não aparecem
  mais um por um na lista: fica só o projeto que você criou. Eles continuam guardados e servem para a próxima vez. Para ver, clique em
  "Mostrar os episódios das séries" no fim da lista ou procure pelo nome. Se você editar um deles, ele volta para a lista.
- **Mais segurança nos relatos de bug:** o Claude só lê do GitHub o que o dono escreveu. O texto de outras pessoas nem é aberto: ele avisa
  que existe e só olha se o dono pedir.

## [1.31.4] - 2026-12-26

**O título e a descrição seguem o jeito do canal.** Os melhores momentos de série saíam com um título genérico e uma descrição sem a sua
cara, porque o Studio não mostrava ao Claude como o canal escreve.

- **Títulos:** o Claude agora recebe exemplos de títulos do canal e imita o jeito: frase sua sobre algo que acontece + nome do jogo. Com o
  canal ligado na tela Canal, os exemplos são os vídeos mais novos; sem ele, vale uma lista que vem com o Studio. Serve para episódio,
  melhores momentos, "Sugestões de título e thumb" e live.
- **Descrições:** uma ou duas frases curtas, como você fala, e no fim o texto de sempre (like, inscrição e redes). Quem nunca escreveu a
  "Descrição padrão do canal" passa a usar a que vem com o Studio. Para mudar: Configurações > Descrição padrão do canal. Para não pôr
  nada: deixe esse arquivo totalmente vazio.
- **"Modelo do título" do perfil da série** vale sempre que você escreve um. Vazio, quem escreve é o Claude.
- **O aviso "título quase todo em maiúsculas"** não aparece mais quando o canal costuma escrever assim.
- **Excluir um vídeo na hora de postar** (issue #41). **Não publicar este** agora pergunta: só tirar da lista (o vídeo fica no PC) ou, nos
  melhores momentos, excluir só aquele arquivo, como o Top 10 (vai para a Lixeira). Também dá pela lixeirinha ou pelo botão direito em
  cada vídeo da lista, e funciona até com o último.
- **Calendário melhor** (issue #42). Abre também ao clicar na data, em português, com a hora junto e os dias que já passaram apagados.
  Aparece também em "Mudar a data", na tela Publicação.
- **Excluir pelo botão direito** (issue #43) nas listas de Shorts e de Vídeos longos. Na tela Publicação, o botão direito tem "Tirar da
  fila".
- **Liberar espaço: "Marcar todos" e "Desmarcar todos"** (issue #44). Projeto com vídeo na fila de publicação ou com tarefa rodando fica de
  fora. Nada vai para a Lixeira antes de você confirmar.
- **Liberar espaço: a barra toda do projeto é clicável** (issue #45), não só o quadradinho.
- Vídeo que já estava pronto não muda sozinho: use "Sugestões de título e thumb" ou edite na revisão.
- **Relato de bug com segurança:** só o bug enviado pelo dono do repositório é corrigido direto. O de outra pessoa é mostrado ao dono antes,
  e nada é mexido sem o sim dele.
## [1.31.3] - 2026-12-26

- **Postar gasta menos do plano do Claude.** A janela que posta no YouTube abre no Sonnet pensando pouco, em vez do modelo padrão do
  Claude Code (que podia ser o Opus). Os cortes e a edição continuam com o modelo de antes. Para trocar: `modelo_postar` no `config.json`.
- **Calendário na hora de publicar** (issue #42). Em Revisar antes de publicar, o botão **Calendário** ao lado da data abre o mês para você
  clicar no dia. A hora que estava na caixa fica, e dá para continuar digitando.
- **Dá para tirar um vídeo da publicação** (issue #41). Com mais de um vídeo na revisão, o botão **Não publicar este** tira só aquele (o
  Top 10, por exemplo) e os outros seguem. O arquivo não é apagado: ele aparece de novo quando você clicar em Publicar outra vez.

## [1.31.2] - 2026-12-25

- **A revisão da série abre de novo.** Ela parava com "Deu erro: could not convert string to float: '00:00:04'" quando o Claude escrevia o
  tempo de um efeito como hora, minuto e segundo. Não precisa analisar de novo: o roteiro que já está pronto abre.

## [1.31.1] - 2026-12-25

- **Legenda na imagem é só dos Shorts.** O vídeo de melhores momentos (e a retrospectiva) não sai mais com a fala escrita na tela. A opção
  "Legenda queimada no vídeo" saiu do perfil da série e das Configurações, e quem tinha ligado não precisa mudar nada. Vídeo que já
  saiu com legenda: clique em gerar de novo. Só os pedaços com legenda são refeitos.
- As legendas `.srt` (as que a pessoa liga no YouTube) continuam sendo feitas em arquivo separado.

## [1.31.0] - 2026-12-25

**O Studio edita sozinho: grave, deixe o vídeo na pasta e receba os Shorts e o episódio prontos para postar.**

- **Botão "Editar sozinho" no Início.** Ele pergunta uma vez qual é a pasta das gravações. Daí em diante o Studio olha essa pasta, e
  cada gravação nova é transcrita, analisada, cortada, conferida e ganha título e thumb. Vem desligado: sem ligar, tudo continua
  como antes. O que já estava na pasta não é editado (dá para pedir uma por uma em Opções).
- **Tela "Prontos para postar".** Cada vídeo com player, título, thumb e o botão **Postar**, que abre a revisão de sempre já preenchida.
  Nada vai para o YouTube nem para as redes sem você confirmar. Em "Mais opções": trocar o título ou a thumb, mexer na edição,
  desfazer as decisões do Studio ou descartar.
- **Um passo pesado por vez, com prioridade baixa**, para o PC continuar usável. Os Shorts ficam prontos antes do episódio, e a gravação
  mais nova passa na frente. O seu clique sempre vence: se você mexer no mesmo projeto, o automático cede a vez.
- **Fechou o Studio ou faltou luz?** Ele continua do passo em que estava. Ao fechar a janela com ele trabalhando, a primeira opção é
  **Minimizar e continuar**.
- **Um vídeo com problema não para a fila.** Depois de 2 tentativas ele vai para "Precisa de você", com o motivo, e o próximo segue.
  Limite do Claude, disco cheio e HD externo desligado não contam como erro: o Studio espera e tenta de novo.
- **Live gravada em partes** é juntada sozinha quando os nomes, os horários e o formato batem. Na dúvida, não junta.
- **Diário.** Tudo o que ele decide sozinho fica escrito, com o motivo. Papo sem graça só sai do vídeo se você autorizar.
- **Melhores momentos de uma série** com um clique, quando ela está há 14 dias sem episódio novo.
- **Ponte do Claude:** `automatico_estado`, `automatico_diario`, `automatico_pausar` e `automatico_continuar`.

### Conferir e consertar sozinho

**O Studio confere e conserta o próprio vídeo antes de mostrar.** Vem desligado: liga em **Prontos > Opções > Conferir e consertar sozinho**.

- **Três conferências:** os números do arquivo (volume, tela preta, som fora), as contas da edição (começo parado, reação cortada, sobra no fim,
  mais de 20 segundos sem nada no episódio) e o Claude olhando como quem nunca viu a live.
- **Um conserto por vídeo, uma vez só.** Depois ele confere de novo. Se não melhorou, volta a versão anterior.
- **Short sem graça é descartado**, só quando a certeza é alta. O vídeo continua no projeto.
- **No episódio, só o pedaço que mudou é refeito.**
- **O título é escolhido entre as sugestões**, sem prometer mais do que o vídeo mostra. As outras opções continuam guardadas.
- O que você mexeu, pôs na fila ou publicou nunca é tocado. Se você publicar um vídeo no meio do conserto, o conserto para antes.
- **Descartou um Short que você queria?** Ele volta em **Prontos > Opções > Shorts que o Studio descartou**.
- Pausou, desligou ou o limite do Claude acabou? Os vídeos que já estavam bons continuam aparecendo em Prontos.
- Desligar a opção no meio de um conserto põe a versão anterior de volta.

### Aprender com vídeos de referência

**O Studio estuda vídeos editados do jeito que você gosta.** Vem desligado: liga em **Prontos > Opções > Aprender com vídeos de referência**.

- **Pasta `aprender`:** ponha nela vídeos que já estão no seu PC. Pode separar em `shorts` e `longos`, ou deixar que o Studio decide.
- **Ele mede** cortes, zooms, textos, música, efeitos, silêncios e pausas, e separa o corte do editor da troca de cena do jogo.
- **Guarda só números.** A imagem, o som e a fala são apagados no fim do estudo. O vídeo vai para `aprender\estudados`.
- **Precisa de 5 vídeos do mesmo tipo para concluir algo**, e nenhum canal pesa mais que 40%. Vídeo do seu próprio canal não conta.
- Só estuda quando não tem nada para editar, e para na hora se chegar gravação nova.
- Vídeo incompleto ou com mais de 4 horas não é estudado, e um que dá erro para de ser tentado depois de 4 vezes.

### Usar o que aprendeu

**O Studio usa o que aprendeu, testa e volta atrás.** Vem desligado: liga em **Prontos > O que ele aprendeu**.

- **Usar na edição:** o que veio dos vídeos de referência entra nos próximos Shorts e episódios: quanto segurar a reação, tempo do texto, zoom,
  música, pausas da fala. Nos vídeos longos, entra com metade da força.
- **O que você mexe e o que você escolheu nas configurações mandam mais.** O seu `config.json` nunca é mudado.
- **Testar nos Shorts:** cada Short sorteia até 3 técnicas, e os números do canal decidem. A que ajuda fica, a que atrapalha sai sozinha.
  Precisa do canal ligado, e anda em meses: aprovar uma técnica leva pelo menos 40 Shorts com 7 dias de números.
- **Freio:** se os 5 últimos Shorts ficarem entre os piores do canal, os testes param por um mês.
- **Aprende com o que você muda:** a mesma mudança em 5 Shorts (esticar o fim, tirar o texto da tela...) passa a vir pronta.
- **Janela "O que o Studio aprendeu":** uma linha por técnica, com de onde veio, a situação e o botão **Desfazer**.
- **Comparar com e sem:** `python -m qualidade.comparar --conhecimento` faz o mesmo material dos dois jeitos, para o teste cego.
- A nota dos Shorts continua igual para todos: o que ele aprendeu nunca entra nela.
- Por dentro: os testes nunca mais abrem o Claude de verdade (um deles gastava o seu plano), e a prova dos links está pronta para rodar
  (`testes/prova_do_link.py`).

### Consertos do teste com uma live de verdade

- Ligar o "Aprender com vídeos de referência" e o botão da pasta de músicas davam erro em vez de abrir a pasta.
- No modo desenvolvedor, ligar a edição automática gravava a sua pasta de gravações no `config.json` do projeto, que vai para o GitHub
  público. Agora essas escolhas ficam num arquivo só do seu PC (`config_deste_pc.json`).
- Uma coisa tentada no começo da live e retomada muito depois fazia o episódio perder tudo o que aconteceu no meio (numa live de 1h47,
  55 minutos, com um chefe junto). Agora, se passaram mais de 3 minutos entre duas tentativas, o meio fica.
- Se o Windows fechava tudo no meio da geração, a edição automática contava como defeito do vídeo e parava em "precisa de você". Agora
  ela espera e continua de onde estava.
- Gerando o episódio, a tela dizia "falta 18 horas" quando faltavam uns 25 minutos. A porcentagem e o tempo agora são os do vídeo inteiro.
- Um episódio bom era barrado por "2 clarões em 1 segundo" onde só havia um corte e a câmera do jogo girando. Em vídeo longo, isso agora só
  avisa. Acima de 3 por segundo (o limite de segurança para epilepsia) continua barrando, e nos Shorts nada mudou.
- Juntando as partes do episódio, a tela ficava em "100%, falta menos de 1 min" até por meia hora. Agora ela mostra quanto falta e avisa
  quando é a última passada no arquivo.

### O que ainda não está bom

- No primeiro teste com uma live de verdade, o episódio saiu com o começo parado e poucos cortes. **Assista antes de postar.**
- Naquela live nenhum Short chegou à nota mínima, então a edição automática não criou nenhum.

## [1.30.0] - 2026-12-25

**Agora existe um Studio só. O antigo saiu de vez, e tudo o que ele fazia está na tela nova.**

- **Atualizar não abre mais outro Studio.** A versão nova baixa ali mesmo, com a porcentagem na tela, e o Studio fecha e volta
  atualizado.
- **O editor de vídeo ficou completo:** cortar com I, O e X, dividir, marcadores, capítulos, introdução, "Cortar mais" e a aba para
  separar a live em episódios.
- **Revisar os Shorts ganhou o que faltava:** quem fala, música e efeitos, ajustar o corte do Short e excluir.
- **Nas Configurações:** pasta de trabalho, placa NVIDIA, marcar câmera, pessoas e cores e os cortes automáticos.
- **Lote de Shorts** e **Analisar várias lives** de uma vez.
- **Vídeos longos > Mais ações:** pedir os cortes grandes ao Claude, copiar o pedido e colar a resposta.
- **Na revisão do episódio** dá para desligar o outro no fim.
- **Arraste um vídeo para dentro da janela** e escolha se é para Shorts ou vídeo longo. **F11** deixa em tela cheia e
  **Ctrl+1, Ctrl+2...** trocam de tela.
- **"🐞 Reportar bug" no botão direito**, em qualquer tela. Na 1.29.0 ele só existia no Studio antigo.
- **Os erros mais comuns aparecem em português** ("o disco está cheio", "faltou memória na placa de vídeo").
- Se o vídeo de uma live foi movido ou apagado, Transcrever avisa em vez de abrir uma janela de escolher arquivo.
- O instalador ficou menor: saíram o player e as peças que só o antigo usava.

## [1.29.0] - 2026-12-25

**Os melhores momentos da série agora saem como um vídeo inteiro, e não como uma pilha de cortes separados por telas de texto.**

- **Acabou a tela "EP 3 · título" no meio do vídeo.** Um episódio emenda no outro direto. O selo "EP 3" no canto e os textos pequenos
  ("5ª tentativa") também saíram. O nome de cada episódio continua só nos capítulos do YouTube.
- **A história anda na ordem em que aconteceu.** Antes, o melhor momento de cada episódio pulava para a frente e o final podia sair fora
  de ordem. Agora o Claude é orientado a achar a história da série e escolher os momentos que contam essa história.
- **Cada cena tem o seu ritmo.** Na correria as pausas somem e o corte é em cima. No drama o silêncio fica.
- **Dois momentos quase colados viram uma cena só**, sem corte no meio.
- **A música acompanha a cena.** Ela entra quando o ritmo muda, segura a cena e depois respira.
- **Série que já estava analisada:** peça a análise de novo para ter a história em ordem. Os momentos já marcados são aproveitados; só o
  roteiro é refeito.
- O Top 10 e a retrospectiva do ano continuam com o texto entre as partes. Para voltar ao jeito de antes na série:
  `"mm_video_inteiro": false` no `config.json`.

## [1.28.0] - 2026-12-24

**Tela nova para montar os melhores momentos, no jeito do editor. A mesma para a live e para a série.**

- **O vídeo montado em cima, a trilha embaixo.** Aperte o play e assista ao vídeo inteiro antes de gerar, um pedaço atrás do outro, com
  um zoom e um cartão simples para dar a ideia. A música só entra no vídeo gerado.
- **Duas trilhas: "No vídeo" e "Fora do vídeo".** Clique num pedaço para ver e escolher: **Tirar do vídeo**, **Pôr no vídeo**, mexer 1
  segundo no começo ou no fim, ligar e desligar efeito e mudar o cartão. Na série também dá para arrastar e mudar a ordem.
- **Você vê onde o pedaço vai entrar.** Clicou num que está fora, a trilha abre uma vaga "entra aqui" e a tela diz entre quais pedaços e
  em que minuto do vídeo. **Ver como fica** toca o fim do pedaço de antes, ele e o começo do próximo.
- **A tela conta o que o Studio já fez sozinho**: quantos pedaços escolheu, quantos efeitos, cartões e músicas pôs.
- **Avisos mais curtos na série.** "Não achei o outro", que aparecia uma vez por episódio, virou uma frase só. O "sai em 1 partes" sumiu.
- As telas de antes, em lista, continuam em **Mais opções**.

## [1.27.0] - 2026-12-24

**As versões "Melhores momentos" e "Resumão" agora saem editadas, e não só com os recortes colados.**

- **Zoom e efeitos nas reações.** Cada grito, susto, risada ou comemoração mais forte que o Studio ouviu ganha um efeito, com pelo
  menos 20 segundos entre um e outro. As reações que o Claude marcou também entram mais. Antes, uma live de 14 horas podia sair
  com 4 efeitos no episódio inteiro.
- **Cartão nos pulos.** Onde o vídeo pula mais de 2 minutos da live aparece "20 minutos depois...". Antes, essas versões
  não tinham nenhum.
- **Música nas entradas.** Toca por até 16 segundos na abertura e depois de cada cartão. Antes, essas versões saíam sem música.
- **Não precisa analisar de novo nem gasta Claude:** é só abrir "Revisar e gerar" e gerar o episódio outra vez.
- **Você escolhe.** Em "Revisar o episódio" dá para desligar cada efeito e cada cartão; nos efeitos que vieram do som está escrito o
  que o Studio ouviu. Para voltar ao jeito antigo: `episodio_melhores_editado` como `false` no `config.json`.

## [1.26.2] - 2026-12-24

**O editor ganhou uma barra de rolagem embaixo da trilha e leva direto para a revisão depois de salvar.**

- **Barra de rolagem na trilha do editor.** Aproxime no **+** e arraste a barra para andar pela live. Também dá para clicar num
  ponto dela ou usar a rodinha do mouse em cima.
- **Consertado: a trilha voltava sozinha.** Com o vídeo tocando, ela pulava de volta para o ponto dele assim que você rolava.
  Agora fica onde você deixou e volta a seguir o vídeo quando você escolhe um ponto.
- **Salvou, já pode revisar.** O aviso de "Edição salva" diz quanto o episódio vai ter e traz o botão **Revisar e gerar**.
- **Revisar o episódio: veja a conversa antes de decidir.** Os avisos de "Uma conversa que parece boa vai sair" agora mostram a hora
  na live, quanto ela dura e o botão **Assistir**, que toca o pedaço ali do lado.
- **Revisar o episódio: o tempo do player não confunde mais.** Ele toca a live original, então mostra o tempo dela inteira. Agora
  está escrito ali, junto com o tempo do episódio.

## [1.26.1] - 2026-12-24

**Conserto da atualização: o Studio não trava mais ao atualizar.**

- **O Studio travava ao fechar para atualizar.** Antes de fechar, ele perguntava à tela se havia edição sem salvar e ficava parado
  esperando uma resposta que não tinha como chegar. Agora ele pergunta sem parar a janela.
- **"Procurar atualização agora" diz a verdade.** Se não conseguir falar com o GitHub, ele avisa e diz o que fazer. Antes aparecia
  "Você já está com a versão mais nova" mesmo quando a procura tinha falhado.
- **Segundo caminho para achar a versão nova.** O GitHub limita quantas consultas cada internet faz por hora. Se a consulta falhar,
  o Studio olha a página das versões, que não passa por essa consulta.
- O botão das Configurações procura mesmo com a procura automática desligada.

## [1.26.0] - 2026-12-24

**Analisar a live gasta bem menos do seu plano do Claude, e o login vencido não estraga mais a análise.**

### Analisar gastando menos
- **A live é lida uma vez só.** Antes o Claude lia a transcrição inteira duas vezes: uma para entender a conversa e outra para
  escolher os melhores momentos. Agora as duas coisas saem da mesma leitura.
- **A transcrição vai mais curta**, com as mesmas palavras: falas seguidas viram uma linha só, com uma hora em vez de duas. Num
  pedaço de teste foram 28% menos tokens.
- **Menos imagens.** O Claude só recebe as miniaturas em que o Studio ficou em dúvida, a tela parada vai uma vez só, e há um teto de
  40 mosaicos por live (uma live de 14 horas podia mandar mais de 300). Passou do teto, ficam os trechos mais compridos.
- **Cada pedido ficou mais leve.** O Claude Code carregava instruções de programador, conectores e plugins que a análise não usa: de
  uns 7.800 tokens por pedido para uns 1.250. Isso vale também para os Shorts e para os outros pedidos do Studio.
- **O modelo certo para cada tarefa.** O Sonnet lê a conversa e o Haiku olha as imagens. Antes ia o modelo padrão do seu Claude Code.
  Para trocar: `modelo_analise` e `modelo_cenas` no `config.json`.
- **O limite acabou no meio? Nada se perde.** O Studio para e avisa, sem insistir. O que o Claude já respondeu fica guardado, e
  **Analisar de novo** continua de onde parou. Antes tudo era pedido outra vez.
- Resposta com erro de formato: o Studio manda consertar só a resposta, sem enviar a transcrição de novo.
- Consertado: live com `%` no nome ("Zerei 100% do jogo") não terminava a análise.
- No fim da análise, os **Detalhes** mostram quantos tokens o Claude gastou.

### Login do Claude
- **Login do Claude vencido: o Studio para e explica.** Antes ele tentava 3 vezes, mostrava o erro em inglês e terminava a
  análise como pronta, mas sem as cenas, a leitura da conversa e os melhores momentos. Agora para na hora e diz o que
  fazer, com o botão para entrar de novo no próprio aviso.
- **Entrar no Claude sem digitar comando:** em **Configurações > Claude**, o botão **Entrar na conta do Claude** abre o login no
  navegador, e **Ver se o Claude está logado** faz um pedido bem pequeno e diz se ele respondeu.
- **Botão novo: Vídeos longos > Analisar de novo.** Refaz só o que faltou ou mudou. Os cortes que você fez ou revisou ficam.
  Antes isso só existia no Studio de antes.

## [1.25.0] - 2026-12-24

**Shorts melhores de assistir, episódio com cara de programa de TV, o Studio ligado ao canal e a conferência antes de publicar.**
São quatro partes do plano `docs/PLANO QUALIDADE.md` lançadas juntas (por isso o número pula da 1.21 para a 1.25). As diretrizes do
canal mudaram junto: abertura, final e nota dos Shorts, e a conversa boa que fica no vídeo longo.

**Shorts melhores de assistir.**

### Shorts escolhidos com nota que dá para conferir
- Antes, o Claude lia só a transcrição, escolhia os cortes e dava nota para si mesmo, tudo de uma vez. Agora são passos
  separados: o Studio **ouve** a live (risadas, gritos, silêncios), o Claude **lê** a conversa com essas marcas e com as que
  você fez durante a live, dá a **nota** de cada trecho, um **juiz** compara os finalistas e só os aprovados ganham título e
  legenda.
- **O Claude olha a tela dos melhores trechos.** Ele vê 6 quadros de cada um e o momento principal em tamanho grande, e diz se o
  acontecimento aparece, se dá para ver no celular e onde está a ação, para o zoom mirar no lugar certo. Gasta alguns pedidos a mais
  da sua assinatura; para desligar, `"olhar_tela": false` no `config.json`.
- **O Studio percebe quando vocês falam ao mesmo tempo** em volta das risadas e gritos mais fortes, e avisa o Claude. É uma pista: às
  vezes ele conta gente a menos.
- A **nota vai de 0 a 100**: virada ou piada (25), quem nunca viu o canal entende (20), prende nos 2 primeiros segundos (20),
  reação de verdade (20) e dá para ver no celular (15). O Claude copia a frase que prova a graça, e o Studio confere se ela
  existe naquele trecho.
- O **juiz** é outra conversa, que não sabe das notas. Ele compara os trechos de dois em dois, duas vezes, em ordens
  diferentes, e responde “eu mandaria isso para um amigo?”.
- **A régua nunca baixa.** Menos de 65 não vira Short, mesmo que não sobre nenhum. Também fica de fora: piada interna, mais de
  15 segundos de explicação, lance sem desfecho, menu que não dá para ler, zoação cruel com pessoa real e trecho que já virou
  Short. Quando nada passa, a lista mostra **Nenhum trecho passou na nota** e o Início para de cobrar.
- Janela nova: **Shorts > Ver os trechos e as notas**. Ela mostra todos os trechos avaliados, os que passaram e os que ficaram
  de fora, com o vídeo já no ponto certo, a nota aberta nos cinco critérios, a frase que prova, o motivo e a opinião do juiz.
- Dessa janela você **troca um Short por outro trecho** ou **faz um Short com um que ficou de fora**: a escolha final é sua. Se
  faltar título e legenda, o Claude escreve na hora, e o vídeo já é gerado. Em **Revisar os Shorts** o mesmo botão se chama
  **Trocar por outro trecho**. Short na fila ou publicado não sai.
- O **gancho não entrega mais o final**, e o corte não cai no meio de uma palavra nem corta a risada.
- **Escolher de novo não muda o número** dos Shorts que você já gerou, editou, agendou, publicou ou escolheu na janela.
- **Parou no meio** (internet, limite do Claude)? Ao pedir de novo, ele continua de onde parou.
- Os Shorts sugeridos pelos **melhores momentos de série** passam pela mesma nota: botão **Dar nota às sugestões da série**. Os
  que já existiam ficam esperando por ela, menos os que você editou, agendou ou publicou.
- Isso custa mais: numa live inventada de 29 minutos, a escolha passou de 43 segundos para pouco mais de 1 minuto e gastou cerca
  do dobro do limite do Claude.
- `python -m shorts.calibrar` compara a nota nova com a antiga nos Shorts que você marcou como bons e ruins.
- O `cortes.json` passou para a versão 4. Projetos antigos são convertidos sozinhos, com cópia.

### O Short bem montado
- **Começo que prende.** O gancho agora tem de 1 a 2,5 segundos e **para antes da virada**: mostra a tensão sem entregar o
  final. Se não couber sem cortar uma palavra, o Short abre direto na ação.
- **Texto curto no começo** (de 3 a 7 palavras), já no primeiro quadro e por 2,6 segundos: quem está passando o feed entende do
  que se trata antes de ouvir. O texto vem da escolha do corte ou de você; o Studio não inventa.
- **Cada corte com o enquadramento dele.** Quando a graça está na reação, a câmera fica em cima e o jogo embaixo, como antes.
  Quando está no que se vê, o jogo ocupa a tela toda e, na hora da reação, corta para o seu rosto. O recorte do jogo vai para
  onde a coisa acontece (antes ficava sempre no meio), e mapa, placar ou menu pequeno aparece de perto na hora em que importa.
- **Todo texto fica na parte da tela que o celular não tapa** com os botões e o nome do canal. Antes a legenda descia além
  dela. Legenda comprida quebra em duas linhas, e palavra enorme diminui a letra em vez de sair da tela.
- **A palavra gritada aparece maior** na legenda, só enquanto é falada.
- **Efeitos de vídeo nos Shorts** (zoom no rosto, tremor, imagem parada...): no máximo 2 por Short, e só com dois sinais de
  acordo (o som e a fala, por exemplo) ou com a sua marca. Quando a imagem para, o som do vídeo para junto, e a música abaixa
  ou para na hora certa. São os mesmos de **Configurações > Efeitos de vídeo**.
- **Final alternado.** Um Short acaba com o INSCREVA-SE e outro acaba seco, logo depois da reação, para os números do canal
  mostrarem qual funciona melhor. Para usar um só: `shorts_final` no `config.json`.
- **Volume do YouTube** (−14 LUFS). No vídeo de teste, os Shorts saíam uns 8 dB mais baixos que isso.
- **O Studio confere cada Short pronto** e avisa se o começo saiu preto, liso ou aparecendo aos poucos, ou se o volume ficou
  fora do padrão.
- **Os sons que você pôs não saem do lugar.** Ligou ou desligou o gancho ou um efeito, ou cortou um pedaço de dentro do Short?
  Cada som continua no mesmo momento do vídeo. Se esse momento saiu do Short, o som fica guardado e volta se você desfizer.
- **Os Shorts que já estavam prontos continuam como eram.** Se você refizer um deles, mudam só a altura da legenda e o volume.
  Para ter a montagem nova, refaça todos, ou exclua o Short e gere de novo.

- **Você decide a montagem.** Em **Revisar os Shorts**, a aba **Montagem** mostra o texto do começo, o gancho, o que aparece na tela,
  cada efeito com o motivo e o final. Mude o que quiser e clique em **Renderizar de novo só este**.

### Consertos nos Shorts
- O som e a imagem do Short acabam exatamente juntos.
- Depois de cortar um pedaço de dentro do Short, os efeitos sonoros dali em diante saíam atrasados. Consertado.
- Se o antivírus segura o vídeo por um instante, o Short não falha mais no fim da geração.

### Consertos depois da revisão dos Shorts
Outro revisor tentou quebrar a escolha e a geração dos Shorts. O que ele achou foi consertado, e cada caso virou teste:
- **Trecho já publicado não volta como Short novo.** Voltava em quatro situações: pela troca, depois de excluir o Short do PC;
  com a mesma piada e pontas diferentes; e quando a fila ou a lista de cortes estragava. A fila agora tem uma cópia.
- **Não dá mais para trocar ou escolher cortes enquanto os Shorts são gerados** (nem gerar enquanto a escolha roda). Antes o
  vídeo podia sair com um trecho e o número de outro.
- **Todo veto do Claude vale**, mesmo escrito de outro jeito ("Crueldade", "25 segundos"). Na dúvida, o trecho não passa.
- **O gancho nunca mostra a frase da piada**, nem quando ela é dita um pouco antes do ponto marcado.
- **Legenda corrigida que veio pela metade** não apaga mais o resto da fala.
- **A prova precisa provar:** uma palavra solta, um silêncio ou a sua marca não bastam para dizer que alguém reagiu.
- **Cena de violência gráfica** não recebe efeito em nenhum ponto do corte.
- **O som do efeito não cai em cima da fala:** o Studio mede quanto ele dura.
- **Short antigo ganhou o botão "Refazer com a montagem nova"** (Revisar os Shorts > Montagem). Excluir e gerar de novo, como a
  tela mandava, tirava o corte da lista.
- Projeto da 1.20.0 não fica mais com dois vídeos de mesmo número; nenhum Short passa de 60 s nem por centésimos; as tags não
  viram letras soltas; gerar de novo não esquece o agendamento; vídeo sem som diz o motivo em vez de só falhar.

### Shorts de jogos diferentes, um dia após o outro
- **Publicar todos os Shorts prontos** agora intercala os jogos: no máximo **2 seguidos do mesmo jogo**, contando os que já
  estão agendados, sempre que houver Short pronto de outro jogo. O que já está na fila não muda de dia.
- Os dias que ficaram **sem Short** no meio da fila são preenchidos primeiro. Antes, os novos iam sempre para depois do último.
- A tela **Publicação** mostra o estoque: quantos Shorts prontos estão sem data, quantos dias eles cobrem, até que dia a fila
  vai e quais dias ficaram vazios.
- Na revisão, um aviso aparece quando vão sair Shorts demais do mesmo jogo, e diz se há de outro jogo para pôr no meio.
- Para mudar o número: `shorts_seguidos_do_jogo` no `config.json` (0 = não intercala).

### Efeitos e sons: você vê, ouve e decide
- **Configurações > Efeitos de vídeo**: a lista dos 12 efeitos do Studio (raiva, susto, falha, suspense...). Dá para ligar,
  desligar, mudar a força, a duração e o volume de cada um, e o botão **Ver num vídeo meu** monta 5 segundos de um vídeo seu
  com o efeito (se alguma live já foi escutada, ele pega um grito para a raiva, uma risada para a risada, e assim por diante).
- **Configurações > Sons criados pelo Studio**: 11 efeitos sonoros curtos (impacto, ding, deslize, suspense, freada, vitória)
  feitos por conta matemática no seu PC, sem arquivo de ninguém: não precisam de crédito. **Nenhum entra num vídeo sem você
  ouvir e aprovar.** Os graves levam notas mais altas junto, porque alto-falante de celular não toca grave.
- Na mesma janela dá para **anotar de onde veio** cada som que você pôs na pasta. Fica em `efeitos\origem_dos_sons.json`.

**Episódio com cara de programa de TV.** Serve para tirar o tempo morto e
manter a história.

### Revisar o episódio antes de gerar
- O botão do projeto agora é **Revisar e gerar o episódio**. Antes de gastar horas gerando, uma janela mostra tudo o que vai sair e
  tudo o que o Studio vai pôr no vídeo, com a duração do episódio pronto.
- **Conversas que vão sair**, com o total de minutos. Cada uma tem o assunto, a duração e o vídeo no ponto certo para você ouvir.
  **Manter** devolve a conversa na hora.
- **Papo que fica, mas pode sair:** o que o Claude achou sem interesse é só sugestão. Sai se você clicar em **Tirar**.
- **Todos os cortes do Claude**, cada um com a sua chave, e a chave das pausas daquele vídeo.
- **Cartões, recapitulação e efeitos:** veja, mude o texto, desligue. **Desfazer** volta a última mudança, e a edição de antes da
  revisão fica guardada em `edicao.antes_da_revisao.json`.
- **Avisos** com o botão que resolve: o desfecho ficou e a explicação dele saiu; uma conversa que parece boa vai sair; a introdução
  saiu; o que o título promete demora mais de 30 segundos; quem não viu o episódio anterior não vai entender; o episódio 1 precisa
  funcionar sozinho.
- Quem gera pelo Studio de antes ou pela automação vê a lista das conversas que saem no começo da geração.

### O Claude entende o papel de cada trecho
- Ao ler a live, ele separa **preparação, progresso, desfecho, contexto, conversa e tempo morto**, e diz qual preparação cada
  desfecho precisa.
- **Desfecho não entra sem a preparação dele.** Se um corte tirava a explicação, o Studio encurta esse corte.
- **Conversa não é silêncio.** Fofoca, história e piada com amigos ficam, mesmo com o jogo parado. Nenhum corte automático tira
  conversa sem você ver.
- **Silêncio protegido:** cena do jogo, chefe chegando, terror, furtividade, quebra-cabeça sendo resolvido e os segundos antes de um
  susto não são cortados como tempo morto.
- **A introdução fica.** O Claude pode aparar um pedaço dela, mas não tirar mais da metade. Só você tira.

### Os pedaços se ligam
- **Cartão curto** onde o vídeo pula tempo ou lugar (“20 minutos procurando a chave depois...”), no máximo 1 a cada 3,5 minutos.
- O **som atravessa a emenda** por 0,4 segundo quando não tem fala no caminho: o próximo trecho entra pelo som, ou o de antes
  termina por cima da imagem nova. No fim de capítulo, a imagem escurece por um instante.
- **Tentativas repetidas** viram uma montagem com contador: ficam inteiras a primeira, a que chegou mais perto, a que deu certo e as
  que tiveram reação forte. Das outras fica só o final.
- **No episódio anterior:** quando o de hoje depende do que passou, entram até 30 segundos dele, dentro da introdução. O Claude
  escolhe as falas, sempre de partes que ficaram no vídeo passado, e o Studio deixa o volume igual ao de hoje.
- **Poucos efeitos**, só nas grandes reações, e só quando dois sinais concordam: a frase que o Claude leu e o som, ou a sua marca.
- **Música** só na recapitulação e na montagem das tentativas.
- Melhores momentos e retrospectiva seguem a mesma regra: **câmera em destaque e zoom** só onde o som confirma a reação, ou onde você
  marcou. Os outros ficam de fora, com aviso, e dá para ligar de volta na revisão.

### Consertos do episódio
- **Palavra comida na emenda:** o som sumia por 0,2 segundo em cima do fim da palavra que encostava no corte. Num teste com falas
  sorteadas, acontecia em 30% a 49% das emendas comuns e em 6% a 27% dos fins de capítulo, conforme o ritmo da fala. Agora, em
  nenhuma.
- **Duração prevista errada:** o cartão do projeto e o editor não contavam os cortes do Claude quando o vídeo também tinha cortes do
  editor. O editor agora avisa quantos são e abre a revisão.
- A **prévia de 10 minutos** de uma live separada em episódios faz o episódio que você está vendo. Antes fazia sempre o primeiro.
- A edição que entra por **Colar edicao.json** ou pela automação passa pelas mesmas regras, e o Studio conta o que ajustou.
- Mudou um corte e gerou de novo? Só o pedaço que mudou é refeito. Os pedaços prontos ficam guardados por 3 dias, se houver espaço.
- **Trecho acelerado:** a imagem ficava 2 quadros atrasada em relação ao som até o fim do trecho. Agora fica na hora certa.
- **Palavra partida no fim da introdução:** um corte que começava dentro dela era encurtado até o segundo cheio, no meio da fala. Agora
  vai até a pausa.
- **Corte começando quase 1 segundo antes:** acontecia com 1 em cada 229 tempos ao guardar a edição (12,997 virava 12).
- Os avisos do canto não tapam mais os botões de baixo das janelas.
- **Corte curto do Claude (2 ou 3 segundos)** podia partir uma palavra ao meio. Num teste sorteado, 26% dos cortes de 2 segundos;
  agora, nenhum.
- **O que você tira sai inteiro, e o que você mantém fica inteiro.** Na revisão, a ponta do corte fica onde você decidiu, entre duas
  palavras. Um cartão escrito ou desligado por você continua assim mesmo se você ligar ou desligar as pausas.
- **Flash e câmera lenta** dos melhores momentos e da retrospectiva também só entram onde o som confirma a reação, como a câmera em
  destaque e o zoom já faziam.

**O Studio ligado ao canal.** Serve para ver o que segurou o público e o que o
mandou embora, em cima dos cortes de cada vídeo.

### Tela Canal
- **Hoje:** o que fazer agora, do mais urgente para o menos: dia sem Short e quantos estão prontos, série sem episódio, Short sem o
  link para o vídeo longo, vídeo pronto parado, lives com o título igual. Funciona mesmo sem ligar o canal.
- **Os vídeos do canal**, com as views em 3, 7 e 28 dias e quanto foi assistido em média. Cada um é comparado com a **mediana dos
  vídeos do mesmo formato e da mesma idade**, com filtro para os bem acima e os bem abaixo.
- **Retenção em cima dos cortes:** clique num vídeo e veja a curva do YouTube com os trechos embaixo. O Studio mostra **onde
  saíram** (“aqui caiu, era a conversa sobre a conta de luz”), **o que pularam** e **o que mais viram**. Clique na queda e o vídeo
  toca naquele ponto, do lado.
- Views, tempo médio, quem ainda assistia aos 30 segundos (3 no Short), inscritos, cliques na thumb e de onde o público veio.
- **Assistiram em vez de deslizar:** o YouTube não entrega esse número a programas. Tem um campo para você copiar do YouTube Studio.
  A régua começa em 70% e, depois de 30 Shorts, vira a mediana do seu canal.
- Com pouca gente assistindo, o Studio mostra a curva e não tira conclusão: com 60 views, 3 pessoas saindo juntas podem ser acaso.

### O que o Studio aprendeu
- **A nota dos Shorts aprende com o público, devagar.** Com 30 Shorts no ar há 7 dias, o Studio confere qual dos 5 critérios da nota
  acerta mais o que segura as pessoas. Se um se destacar de verdade, ele **sugere** mudar o peso só dele, no máximo 10%. Só muda se
  você aceitar, e tem botão de **desfazer**. A próxima conferência espera 20 Shorts novos.
- **Conta a posição, não o valor:** um Short que explodiu não muda a regra. A vantagem do Short curto também é descontada.
- **Depois de mudar, ele confere se ajudou.** Se os Shorts seguintes seguraram menos, sugere voltar.
- **Final seco ou INSCREVA-SE?** O Studio alterna os dois. Com 30 Shorts no ar há 7 dias, ele mostra qual segurou mais o público e
  quantos inscritos cada jeito trouxe. Quem decide é você, com um clique.
- **Vídeos longos:** uma tabela mostra em que tipo de trecho o público sai (ou volta para ver de novo) mais do que o tempo dele
  explicaria. A partir de 20 episódios medidos, o que passar do acaso vai no pedido da edição, como pista.
- **Melhores momentos:** a leitura da retenção é **automática**. Entram as quedas e também os **picos**, e nada do que o Claude já
  tinha lido no gráfico se perde. Sem o canal ligado, continua valendo o pedido de antes.
- **O começo dos vídeos:** quanto do público ainda está aos 3 segundos (Shorts) ou aos 30 (vídeos longos e lives), e quais seguraram
  mais e menos.

### Enviar direto pelo Studio (opcional)
- **O Studio pode mandar os vídeos para o YouTube sozinho**, sem você arrastar arquivo. Funciona como antes: você revisa, clica em
  Confirmar, e só então ele envia. Vem desligado: ligue em Canal > Conta (passo 4).
- **Nunca sai sem querer:** o vídeo sobe sempre **privado**. A thumb, a playlist e as legendas vão em seguida, e a **data é a última
  coisa**. Se o horário passou enquanto subia, ele fica privado e o Studio pede outra data (o YouTube publicaria na hora).
- **Não sobe duas vezes:** caiu a internet ou o PC desligou, continua de onde parou. Antes de enviar, o Studio confere se o mesmo
  arquivo já não está entre os 50 vídeos mais novos do canal.
- **Envio de teste obrigatório:** antes de ligar, um vídeo de 5 segundos vai para o canal, privado, para você conferir.
- Na tela Publicação: **Mudar a data** (muda também no YouTube) e **Completar o que faltou** (só a thumb ou a playlist que falhou).
- Dá para pôr thumb em Short. O link do vídeo longo entra na descrição dos Shorts sozinho.
- O “Vídeo relacionado”, a tela final e o Testar e Comparar o YouTube não deixa fazer assim: continuam no YouTube Studio.
- O jeito de sempre, pelo Claude no Chrome, continua como padrão e como reserva.
- **Conserto:** a lista de publicação não se perde mais se outro programa prender o arquivo dela por um instante.

### Título, thumb e descrição
- **5 opções de título** na revisão antes de publicar (vídeo longo): cada uma conta um fato do vídeo e mostra a **frase dita nele que
  prova**. Título sem prova, repetido ou que só grita ("INSANO!!!") não entra na lista.
- **3 thumbs prontas**, com quadros do próprio vídeo: a câmera grande no momento da reação, até 4 palavras e o número do episódio.
  Aparecem também **no tamanho do celular**, com aviso quando uma ficou parecida com a de outro vídeo. Quem escolhe é você.
- **Revisor:** aponta erro de português (com botão Corrigir), descrição que fala mal do próprio vídeo, título que não conta nada e
  palavrão no título. Palavrão no título e título repetido pedem uma confirmação a mais. Na fala, palavrão continua liberado.
- **O episódio novo já sai com o link do anterior e o da playlist** na descrição.
- **Arrumar as descrições dos vídeos antigos** (tela Canal): a lista do que está errado em cada um ("Increvam-se", "Me sigão") e do
  link do próximo episódio que falta. Só muda o que você marcar, só a descrição, e dá para desfazer por 30 dias.
- **Preparar a live** (tela Canal): diga o jogo e o que vai acontecer e receba 5 títulos, a descrição e 3 thumbs com cenas antigas do
  mesmo jogo. O título só fala do que você escreveu: número inventado e título sem o jogo não entram.
- **Depois da live**, a lista de hoje diz o que falta fazer com ela: o episódio, os Shorts.
- **Acabamento:** a tela final e o teste de thumbs só existem no site do YouTube. O Studio lista os vídeos em que faltam e o Claude faz
  no Chrome, só nos que você marcar.
- **Consertos na revisão:** a caixa da descrição ficava espremida e os campos da série, empilhados.

### Chat da live (opcional)
- Com o Studio aberto durante a live, ele anota a hora das mensagens e das risadas do chat. Os minutos em que o chat disparou ajudam a
  achar os melhores momentos. **Nome e texto de quem escreveu não são guardados**, e tudo some em 30 dias. Vem desligado: Canal > Conta,
  passo 5. O vídeo precisa ter o nome que o OBS dá (com a data e a hora).

### Ligar o canal
- **Guia ilustrado** que abre cada página do Google no lugar certo: `LIGAR O CANAL.html` (Canal > Ligar o canal > Abrir o guia).
- **Só leitura**, a não ser que você dê a permissão de enviar vídeos. A senha é digitada na página do Google. A autorização fica só no seu PC, cifrada pelo Windows, e não aparece na
  tela, no registro nem no relato de bug.
- Os números se atualizam ao abrir o Studio, no máximo uma vez por dia. **Desligar o canal** apaga do PC tudo o que veio do YouTube
  e as contas feitas em cima. Os pesos que você aceitou ficam.
- **A escolha é sua:** usar também as contas do Studio (mediana, quedas, aprendizado) ou só os números do YouTube. O YouTube tem uma
  regra sobre isso, e o guia explica.

### Consertos depois da revisão do canal
- **Mudar a data** e **Completar o que faltou** voltavam para "agendado" sem fazer nada quando a tela relia a fila. Agora valem.
- Dois envios nunca rodam ao mesmo tempo, nem com duas janelas do Studio abertas (podia subir o mesmo vídeo duas vezes).
- Se a resposta do YouTube se perde na hora de marcar a data, o Studio diz que não sabe qual data vale e acerta na próxima vez. A hora é
  conferida de novo em cada tentativa, para o caso de o PC ter dormido.
- Ligar outra conta pede um envio de teste novo. **Desligar o canal** para o que estiver lendo e apaga também os pedidos com descrição
  e os envios pela metade.
- Descrições antigas: só entram as trocas que a lista mostrou, o áudio não vira inglês e **desfazer** volta sempre ao texto original.
- O gráfico de um Short publicado continua no corte com que ele saiu, mesmo que o Short tenha sido refeito.
- Desligar o chat para a leitura na hora. Sem as contas do Studio ligadas, a tela mostra só os números que o YouTube manda.

**Conferir antes de publicar.**

### Que jogo gravar
Na tela Canal, uma janela nova ajuda a comparar ideias antes de gastar uma tarde gravando.
- **Nota de 0 a 100 por jogo ou tema**, somada das suas respostas a 9 perguntas curtas: espaço para canal pequeno (peso 30),
  encaixe com o canal e com os amigos (30), procura (20) e momento (20). Os pesos mudam. Cada pergunta de pesquisa tem o botão que
  já abre o lugar certo (busca do YouTube, Steam, Google Trends).
- **O que falta responder aparece**: em vez de inventar, o Studio mostra entre que notas o jogo pode ficar.
- **A previsão fica guardada.** Clicou em "Vou gravar", a nota não muda mais. 28 dias depois do vídeo, você diz como foi (ou, com o
  canal ligado e as contas aceitas, o Studio vê pelos números). Com 6 resultados, ele começa a dizer se a nota acerta.
- Procura e momento mudam rápido: resposta com mais de duas semanas pede para olhar de novo.
- A pesquisa é sua: as regras da API do YouTube não deixam usar os dados dela para criar uma nota.

### Pronto para publicar?
- Quadro novo em **Revisar antes de publicar**. Assim que a janela abre, o Studio mede o vídeo pronto e mostra o que está errado, o que
  só você pode conferir e o que está certo. Vale para Short, episódio, melhores momentos, Top 10 e retrospectiva.
- **Imagem e som** (pede um “Publicar assim mesmo”): volume fora do padrão, som e imagem separados, tela preta ou congelada, clarões
  demais e palavra cortada numa emenda. Cartões, imagem parada de propósito e o outro não contam como defeito.
- **Edição** (só avisa): o título promete algo que ninguém fala no vídeo, desfecho sem a preparação, Short sem virada, som em cima da
  fala e jogo parado por mais de 30 segundos sem ninguém falar.
- **Já publicado:** mostra quanto do vídeo já saiu em outro lugar. Se mais da metade já saiu no mesmo formato, pede para você escrever
  por que este é diferente (e lembra a resposta).
- **Regras do YouTube** (avisa e explica): palavrão no título, violência gráfica na thumb e nos 7 primeiros segundos, edição própria e
  história. O Claude olha 4 quadros do começo e a thumb. Se parecer que há criança ou adolescente, o Studio para e pede para você
  conferir a regra de hoje. Quem aprova ou monetiza é o YouTube: o Studio não promete isso.
- **Preparar a live** ganhou a lista do que conferir antes de abrir a live.
- Pelo Claude (automação), publicar também passa por essa conferência: ações `conferir_medir` e `conferir_ver`.

### Consertos depois da revisão das janelas novas
Outro revisor tentou quebrar as duas janelas novas. Os 31 defeitos que ele achou foram consertados, e quase todos viraram teste:
- **Vídeo estragado não sai mais calado.** Se o arquivo não abre, ou se a lista de cortes ou o roteiro estragou, o Studio para e avisa.
- **Trocar a thumb confere a thumb nova.** Antes valia o que o Claude viu na antiga. E, se o vídeo for gerado de novo no meio da
  conferência, o resultado do velho é jogado fora.
- **Mudou o corte e não gerou o Short de novo? O Studio avisa.** Também confere a palavra cortada dentro do Short, na abertura e no
  começo e no fim do episódio.
- **O que não deu para medir aparece como “só você pode conferir”**, não mais como certo: sem transcrição, vídeo longo, projeto antigo.
- **“Publicar assim mesmo” só vale para o que você leu.** Defeito novo pergunta de novo, e com mais de 12 a lista diz quantos faltam.
- **O motivo de repetir não se preenche mais sozinho.** A frase da outra vez vira um botão.
- **Menos alarme à toa:** tela preta curta ou menu parado longe de um corte só avisa (pode ser do jogo), e “10 anos de canal” não é
  mais idade de criança. Já “ele tem doze anos” agora é.
- **Sem o Claude**, o Studio não fica tentando olhar as imagens a cada vez: diz para você olhar e tenta de novo depois de 12 horas.
- **Que jogo gravar:** vídeo que saiu antes da previsão não conta como acerto; 45 dias depois de “Vou gravar”, a lista de hoje
  pergunta se já saiu; e uma linha estragada no arquivo não derruba mais a janela.

## [1.21.0] - 2026-12-24

**Qualidade de vídeo em primeiro lugar.** Primeira parte do plano que está em `docs/PLANO QUALIDADE.md`.

### Zoom que não treme e mira no lugar certo
- O zoom dos melhores momentos tremia: um ponto parado da imagem chegava a dar solavancos de 3 pixels e a **voltar** 1,3
  pixel. Agora, enquanto ele aproxima, o maior solavanco é de 0,09 pixel, e ele nunca volta (medido com `testes/medir_zoom.py`).
- O zoom leve **volta macio** ao tamanho normal, em um quarto de segundo. Só os zooms fortes acabam de uma vez, porque ali o
  corte seco faz parte do efeito. O tempo da volta é o campo `saida` do catálogo.
- O zoom **mira o rosto** quando a reação é grande, em vez do meio da tela, e mira a ação quando o Studio sabe onde ela está.
- Quando o zoom é no jogo, **a sua câmera fica parada** no lugar dela. Antes ela era ampliada junto e o rosto podia sair
  cortado na beirada da tela.
- A cartela de troca de episódio também tremia um pouco ao aproximar. Consertado.
- As peças já prontas de melhores momentos são refeitas na próxima geração, por causa dessa mudança.

### Catálogo único de efeitos
- `padrao/efeitos_video.json` junta num lugar só o que cada efeito faz (raiva, tristeza de brincadeira, susto, vitória, falha,
  silêncio, suspense, ironia, risada, confusão, detalhe da tela e zoom leve): tamanho, duração, cor, som, o que a música faz,
  de quanto em quanto tempo pode aparecer e o botão de desligar. Os melhores momentos já usam o zoom dele; Shorts, episódio
  e retrospectiva entram nas próximas etapas.
- Regras que valem para todos: um efeito só entra com **dois sinais de acordo** (o som e a fala, o som e a tela) ou com a sua
  marcação; nunca em cena de violência gráfica; nenhum som em cima de fala; o mesmo som só volta depois de 60 s.
- As cores dos efeitos não mexem mais no resto da imagem: as receitas comuns convertiam o trecho inteiro e perdiam um pouco
  da cor até fora do efeito.

### Vídeo relacionado dos Shorts
- O **Vídeo relacionado** é o único link clicável que leva de um Short para o vídeo longo (o link escrito na descrição não
  abre), e o Studio nunca pedia para preencher. Agora o pedido de publicação manda o Claude escolher o vídeo longo certo,
  quando ele já está no ar. A tela de revisão diz para onde cada Short vai levar.
- O YouTube só aceita vídeo que já está no ar. O Short que sai antes, ou junto com o episódio, vira **pendência**: a tela
  Publicação mostra quantos faltam e, em **Ver e ligar**, você marca um por um e pede ao Claude. Ele muda só esse campo.
- Os **Shorts antigos** sem o link também aparecem nessa lista. Dá para trocar o vídeo, dizer que já está ligado ou tirar da
  lista. Nada muda no YouTube sem você marcar o Short e confirmar.

### Retrospectiva do ano com o motor dos melhores momentos
- **Vídeos longos > Retrospectiva** mostra todas as lives que estão no PC, com a data e o jogo de cada uma, para você
  conferir. Dá para procurar também em outra pasta (HD externo, playlists baixadas) e preencher o jogo de várias de uma vez.
  A data que o Studio não tem certeza aparece em destaque: ela não vira “mês” na tela enquanto você não confirmar.
- Depois de criada, ela tem a **mesma tela de revisão da série**: assistir cada momento, trocar, tirar, mudar de lugar e
  mexer no começo e no fim, mais a frase do fim. Um momento só muda para um bloco que combina com ele.
- O Claude do PC também consegue fazer tudo isso pela ponte (`retrospectiva_do_ano`, em `docs/AUTOMACAO.md`).
- A retrospectiva passa a usar a mesma "máquina" da série: tira intro, despedida e espera de cada live, não corta palavra,
  acerta o som em −14 LUFS e faz capítulos, thumbs e Top 10. Antes era uma emenda simples de clipes.
- O vídeo **abre direto num dos melhores momentos do ano**, segue com **um bloco por jogo, na ordem do ano**, pode ter até 2
  blocos de tema no meio (uma piada que se repetiu) e **termina no auge**, com um agradecimento curto e o outro do canal.
- A etiqueta no canto passa a ser **“Jogo · mês”**, e a cartela de cada bloco mostra o jogo e os meses.
- Um jogo ocupa no máximo 30% do vídeo, e todo jogo com momento forte aparece. A mesma cena que está na live inteira e no
  episódio publicado entra uma vez só. Número na tela só se vier dos dados (nada de “200 lives” inventado).
- Lives de tamanhos e FPS diferentes podem ficar no mesmo vídeo: ele sai no maior tamanho (até 1080p), e o Studio sabe onde
  está a sua câmera em cada uma. Isso vale também para séries com episódios de formatos diferentes, que antes saíam todas
  no formato do primeiro.
- As retrospectivas antigas continuam abrindo. Para criar uma do jeito antigo, use o Studio de antes.
- Projeto de série e de retrospectiva agora tem uma miniatura de verdade na lista (era um quadrado preto).

### Um ano inteiro sem transcrever tudo
- Transcrever centenas de horas demoraria semanas. Na retrospectiva, o Studio **escuta todas as lives** (uns 40 segundos por
  hora), junta com o que já foi escolhido antes (Shorts, episódios, séries e as suas marcas) e **só transcreve os pedaços que
  prometem**, com folga para o contexto. Aí o Claude lê esses pedaços e escolhe.
- Nenhum jogo ou live come o tempo dos outros, e o que já foi analisado antes é aproveitado. Se o PC desligar no meio, ele
  continua de onde parou. Uma live com problema fica de fora com um aviso, e as outras seguem.
- Os limites (até 6 horas novas transcritas e 12 lidas pelo Claude) mudam em `triagem_teto_horas` e `triagem_ler_horas`.

### Banco de momentos
- Toda live analisada passa a alimentar um arquivo só, `momentos.db`, na pasta de trabalho: o que cada live tem de bom, a nota,
  o tipo, se você marcou na hora e **em quais vídeos cada pedaço já foi usado**. Na retrospectiva do ano que vem, boa parte da
  escolha já estará feita, mesmo de live apagada. (O vídeo continua sendo preciso para mostrar o momento.)
- Se o arquivo sumir ou estragar, o Studio refaz sozinho a partir dos projetos.

### Melhores momentos de série na duração certa
- O vídeo mirava **2 minutos por hora de jogo** e não deixava passar de 3. Agora o ponto de partida é **6 minutos por hora**
  (perto de 10% do que foi jogado), com pelo menos 60 minutos quando há material. Dá para mudar em Configurações. Quem já
  tinha mexido nesses números continua com os seus.
- Só mudar esse número não bastava, porque uma peça segurava a outra: o Claude marcava no máximo 10 momentos por hora e cada
  episódio podia dar no máximo 5. Agora ele marca o dobro do que cabe no vídeo, e o limite de cada episódio acompanha o
  tamanho dele. Episódio de live comprida pode dar mais momentos que um episódio curto.
- O que manda continua sendo o **material bom**: momento morno não entra para completar a duração. Com pouco material, o vídeo
  sai mais curto.
- **Duas durações para você comparar:** antes de gerar, o Studio oferece fazer também uma versão curta (a duração de antes).
  Você assiste às duas lado a lado, clica em **Ficar com esta** e escolhe se vale para as próximas séries. A outra vai para a
  pasta `antigos`, sem apagar nada. Enquanto você não escolhe, a série não pode ser publicada.
- Cada episódio agora abre com o **primeiro** momento forte dele, e não com o mais forte de todos. Num episódio com muitos
  momentos, isso mostrava a vitória antes das tentativas.
- Uma piada forte não conta mais como momento parado: antes, só podia entrar uma por episódio.
- Consertado: com um título muito comprido, a **Parte 2** era gravada por cima da Parte 1, e as duas iam para o YouTube com o
  mesmo título.
- Quando a análise ou a geração de uma série termina, o aviso no canto da tela já tem o botão do próximo passo.

### O Studio agora escuta a live
- A análise marca sozinha onde tem **risada, grito, susto, silêncio e silêncio que estoura**, com a hora e a força de cada
  um. Essas marcas vão junto com a transcrição que o Claude lê (`[RISADA 3s]`, `[GRITO]`) para escolher os melhores momentos da
  série, da retrospectiva e da versão Melhores momentos.
- O grito é medido pela **sua voz contra a média dela** nos últimos minutos, e não pelo volume: jogo alto não vira grito.
- Na primeira vez ele baixa um modelo pequeno (28 MB). Sem internet, aparece um aviso e a análise segue como antes. Leva uns
  40 segundos por hora de live (medido num computador de 4 núcleos), junto com as outras etapas.
- **Ainda erra:** risada de personagem do jogo conta como risada, e muitos gritos passam batido quando o jogo está alto. Foi
  medido com misturas de sons, ainda não com uma live de verdade. Por isso as marcas valem como reforço, nunca como regra.
- Para desligar: `"detector_sons": false` no `config.json`.

### Marcar momentos durante a live, e o OBS
- Guia novo, **`docs/GRAVAR NO OBS.md`** (botão em Configurações > Ajuda): como gravar a sua voz separada do jogo e dos amigos (é o que mais ajuda o Studio a
  achar os gritos) e como ligar um atalho que marca o momento na hora.
- O Studio sabe ler essas marcas: os capítulos que o OBS grava no vídeo, um arquivo `<nome do vídeo>.marcas.txt` ou a hora do
  relógio.
- **Todo ponto que você marcar vira momento** nos melhores momentos da série, na versão Melhores momentos e na retrospectiva,
  mesmo que o Claude não veja nada ali. Só fica de fora o que cair na intro, na despedida ou no outro. O roteiro também fica
  sabendo que foi você quem marcou.
- **Juntar partes** não perde mais as marcas: elas vão para o vídeo juntado, com o tempo certo. Antes, os capítulos sumiam ou,
  quando só a segunda parte tinha, apareciam no lugar errado.

### Placa de vídeo da Intel
- O Studio pode usar a placa da Intel para gerar os vídeos mais rápido, mas **só depois de medir no seu PC** que a imagem não
  piora: ele compara com o jeito de hoje e só libera se ficar igual, não crescer demais e for mais rápido. Sem a medição,
  nada muda. Se a placa falhar no meio, ele refaz o trecho do jeito de hoje.
- Para medir: **Configurações > Placa da Intel > Medir a placa da Intel**. Ele usa o vídeo mais novo da pasta de vídeos e mostra
  o resultado ali mesmo.

### Nenhuma palavra cortada, nada repetido
Antes de lançar, a série e a retrospectiva passaram por uma revisão feita para achar defeito. Estes apareceram e foram
consertados (os primeiros já existiam na 1.20.0):
- **Emendas:** quando um momento dá lugar ao outro, o som do primeiro segue por até 1 segundo. Se nessa hora começava outra
  frase, ela era cortada no meio. Com falas sorteadas, isso acontecia em 27% a 43% das emendas; agora, em nenhuma.
- **Intro, papo e despedida:** o som deles podia vazar por uma fração de segundo na emenda, e a borda que fugia deles cortava a
  palavra. Na retrospectiva, a despedida de uma live que já estava transcrita podia até aparecer no vídeo.
- **Mesma cena duas vezes:** dois momentos vizinhos podiam se cruzar e repetir alguns segundos.
- **Montagem das tentativas:** cada pedaço agora começa e termina na ponta de uma palavra.
- **Final da série:** a última palavra sumia por baixo do outro. Agora o outro só entra depois dela.
- Cada emenda perdia ou repetia uns milésimos de som, o que dava um estalo quando alguém falava na hora.
- A cor da imagem dava um pulo quando ela parava, no fim da retrospectiva e nas cartelas.
- Na retrospectiva, dois jogos com o mesmo começo de nome ("The Legend of Zelda: ...") apareciam com o mesmo nome na tela, e
  jogos com o nome só em japonês viravam um só.
- **Dois vídeos com o mesmo número** na pasta ("02 - a.mp4" e "02 - parte 2.mp4") eram tratados como um só, e metade dos
  momentos sumia. Agora o Studio para e diz quais renomear. Vídeo sem número ganha um que ninguém usa.
- **Episódio ou live que ficou de fora da análise** (vídeo apagado, HD externo desligado, Claude parado) agora aparece no alto
  da revisão e no checklist. Antes o vídeo saía sem ele, e isso só estava escrito no registro da tarefa.
- **Queda de energia no meio da geração:** uma parte marcada como pronta podia voltar vazia, e o vídeo saía com a imagem parada
  no fim, dizendo que deu certo. Agora cada parte guardada é conferida antes de ser usada, e o vídeo pronto também (série,
  retrospectiva e episódio).
- **Música o tempo todo:** a trilha usava 134 MB de memória por minuto de vídeo e podia travar o PC num vídeo de uma hora. Agora
  ela é feita um minuto de cada vez.
- A cartela do **Top 10** com título comprido fica mais tempo na tela (até 3 segundos): em 1,2 segundo ninguém lia.
- **Fim da fala no Short:** com música, efeito sonoro ou bip, os últimos 0,13 segundo da voz sumiam (a piada que acaba na última
  sílaba perdia a sílaba). O clarão com efeito sonoro dos melhores momentos perdia 0,05 segundo. Agora o som vai até o fim.
- Um número errado no arquivo dos efeitos (`efeitos_video.json`) não para mais a geração: vale o que vem com o Studio.

### Som no tempo certo quando a gravação falha
- Live que perdeu um pedaço do som (ou em que o som começa um pouco depois da imagem) ficava com a **transcrição adiantada
  dali em diante**: cortes no lugar errado, legenda fora da hora e, nos melhores momentos, som na frente da imagem. Agora o
  Studio põe silêncio onde falta som, e tudo continua no tempo. Vale para Shorts, episódio, Juntar partes, série e
  retrospectiva. (As transcrições já feitas não mudam: se uma live antiga tem esse problema, transcreva de novo.)

### Trocar um vídeo, analisar de novo
- Se você troca um episódio por outro com o **mesmo nome** (baixou ou exportou de novo), o Studio percebe: transcreve de novo e
  refaz as partes do vídeo. Antes ele seguia com a transcrição e até com a **imagem antiga**, sem avisar.
- **Analisar de novo** pergunta antes de trocar um roteiro que você já revisou, e o seu continua no **Desfazer**. A frase do
  fim que você escreveu também fica.
- Se o Claude parar de responder no meio da análise do ano, o Studio não insiste em cada live: guarda o que está pronto, avisa,
  e a próxima análise continua dali. Série já analisada não é pedida de novo ao Claude só por causa do detector de sons.
- Vídeo sem nenhum som agora fica pronto, com um aviso. Antes o Studio trabalhava até o fim e parava com erro.

### Quem pode mandar no Studio
- **A ponte do Claude só faz o que está no manual.** Antes ela aceitava qualquer botão que não estivesse na lista de proibidos, e
  dava para postar no Reels e no TikTok ou apagar o login do robô sem ninguém confirmar. Agora isso é só na tela, com você.
- **Um site aberto no navegador não consegue mais apertar os botões do Studio.** O motor das telas roda só neste PC, mas uma página
  mal-intencionada podia mandar pedidos para ele. Agora ele confere de onde o pedido veio.
- **Reportar bug** esconde melhor o que é pessoal: o nome da pasta do usuário de qualquer jeito que ele apareça, a pasta do
  OneDrive, o endereço do canal e a chave de transmissão da live.
- Nome de projeto nunca aponta para outra pasta do PC. Jogo que começa com ponto (".hack") agora abre no editor.

### Consertado
- Ao gravar uma edição, se o antivírus ou a nuvem estiver lendo o arquivo na hora, o Studio tenta de novo por uns 2 segundos em
  vez de dar erro. E ele espera o disco confirmar, para a edição não sumir numa queda de energia.
- Live com um nome que o Windows guarda para ele ("CON", "AUX") dava erro ao criar o projeto.
- Ao gerar os melhores momentos, o Studio não achava o volume que a análise já tinha medido: as esperas dentro de um momento
  eram cortadas sem olhar o som do jogo, e o som das transições saía num volume padrão.
- O botão **Guia: PUBLICAR no YouTube** (Configurações) não abria nada: procurava um arquivo com o nome errado.

### Qualidade: antes e depois
- **Comparar com a versão anterior** (Configurações > Qualidade, ou `Medir qualidade.bat` no modo desenvolvedor): o Studio faz
  o mesmo material (Shorts, 10 min do episódio ou a série) com a versão anterior e com esta, mede os vídeos e abre uma página
  com **teste cego**: você escolhe o melhor sem saber qual é o novo. Nada muda nos seus projetos, e dá para fechar no meio e
  continuar depois.
- O que ele mede em cada vídeo: volume, tela preta, imagem congelada, clarões por segundo, silêncios, se o som e a imagem
  começam juntos, palavras cortadas nas emendas e uma folha com os quadros de cada corte.
- **Kit ouro:** marque uns 20 Shorts bons e 20 ruins, com uma frase do porquê. Serve para conferir se a nota dos cortes separa
  mesmo o bom do ruim.
- Por dentro: pasta nova `app/qualidade/`, tela em `interface_web/qualidade.py` e `web/qualidade.js`, `Medir qualidade.bat` e
  `testes/test_qualidade.py`.

## [1.20.0] - 2026-12-22

**Melhores momentos de série:** uma playlist de episódios já publicados vira um vídeo com os melhores momentos e um Top 10,
sem a intro, a despedida e o outro de cada episódio. Fica em **Vídeos longos > Melhores de uma série** (passo a passo no
COMO USAR, seção 4). O Studio marca os momentos com o Claude, monta o roteiro, você revisa e ele gera os vídeos, as
legendas, ideias de thumb e sugestões de Shorts. Primeira versão deste recurso: confira o vídeo antes de publicar.

### Por dentro
- **Fase 0 — reproduzir e medir o defeito do "Melhores momentos" de playlist.** Nada no Studio mudou ainda; só
  entraram ferramentas de teste:
  - `testes/amostra_playlist.py`: uma playlist de amostra (3 episódios já "publicados", cada um com intro falada,
    gameplay com 3 picos, despedida e um outro de 8 s com música, em que o Whisper "inventa" um "Obrigado por
    assistir"). Cada parte tem uma cor num canto do vídeo, para saber de onde veio cada segundo do vídeo final.
  - `testes/medir_playlist.py`: roda o fluxo de hoje inteiro (Juntar partes → analisar → versão "Melhores
    momentos" → gerar o episódio) e escreve o relatório (`python testes/medir_playlist.py 600 sinais`).
  - `testes/test_1_20_0.py`: testes que PROVAM cada defeito (intro protegida no começo, intros/outros de cada
    episódio sem o Claude, pedido que não proíbe nada, episódios colados, palavra cortada ao meio, ordem e duração
    fixas). Quando uma fase consertar um defeito, o teste dele passa a conferir o jeito certo.
  - Relatório: `docs/relatorios/DIAGNOSTICO-1.20.0-fase0.md`.
- **Fase 1 — série de fontes e perfil por série** (ainda sem tela: pela ponte do Claude):
  - **Projeto de série** (`videos_longos/serie_melhores.py`): a pasta da playlist (`01 - título.mp4`, `02 - ...`)
    vira um projeto "melhores momentos de série" em que **cada episódio é uma fonte separada**, com o número e o
    título tirados do nome do arquivo (o `(completa).mp4` é ignorado). Nada de juntar tudo num vídeo só.
  - **Perfil por série** (`perfis_series\<série>.json` na pasta de trabalho): jogo, gênero, palavras de intro e de
    despedida do jogo, clima da música, duração alvo, Top 10, legenda queimada, modelo de título e cor de destaque.
    Série nova copia o perfil padrão do canal; dá para reaproveitar o perfil de outra série.
  - **Tira o outro do canal de cada episódio baixado:** o Studio compara o "desenho" do volume do fim do episódio
    com o do seu `outro\` e acha onde ele começa. Se não achar, tira os últimos "duração do outro + 2 s" e avisa.
  - **Filtro de alucinação do Whisper:** "Obrigado por assistir", "Legendas pela comunidade Amara.org" e parecidas,
    quando estão sozinhas, repetidas ou o Whisper mesmo duvida, ficam marcadas (vão virar zona proibida na Fase 2).
    A transcrição passa a guardar o quanto o Whisper achou que não tinha voz e a confiança dele em cada frase.
  - **O Juntar partes grava onde cada parte começa e termina** (`<vídeo>.partes.json`), e o Transcrever marca
    `[=== EPISÓDIO N: título ===]` na transcrição para o Claude.
  - **Aproveita o que já foi feito:** cada episódio é um projeto leve próprio. Se o mesmo episódio já foi preparado
    (para outra série, ou o mesmo arquivo em outra pasta), o Studio não transcreve nem mede de novo.
  - **Ponte do Claude:** ação nova `melhores_momentos_serie` (`"fazer": "analisar"`); o andamento fica em
    `automacao/resultados/`. O `docs/AUTOMACAO.md` avisa para **nunca** usar Juntar + versão Melhores numa playlist
    de episódios já publicados. O `"gerar"` vem nas próximas fases.
- **Fase 2 — zonas proibidas** (o que nunca entra nos melhores momentos):
  - **Novo `autoedit/zonas.py`:** marca intro, despedida, outro do canal, frases inventadas pelo Whisper e telas de
    menu/carregamento. A intro só vale se encostar no começo do episódio, a despedida só no fim (palavras do canal +
    do perfil da série + `mm_palavras_intro`/`mm_palavras_despedida` do `config.json`). Num vídeo juntado, acha o
    outro de cada episódio no meio. Fica em `analise\zonas.json`.
  - **A intro não é mais "protegida" nas versões Melhores momentos e Resumão** (antes ela abria o vídeo sempre).
    Nas outras versões (Padrão, Enxuto, Bem enxuto) continua protegida, como antes.
  - Momento que encosta numa zona **recua a borda**; se sobrar menos de 12 s, sai. Dois momentos perto não se
    juntam mais "por cima" de uma zona (o `JUNTAR_SE_PERTO` puxava intro e outro para dentro).
  - As zonas são calculadas na análise de toda live e no preparo de cada episódio da série.
  - Resultado: o jeito antigo (Juntar + Melhores, sem o Claude) já não põe intro, despedida nem outro no meio do
    vídeo. Os testes que provavam os defeitos viraram testes de que estão consertados; `test_versoes.py` atualizado.
- **Fase 3 — pedido novo de momentos** (`autoedit/momentos_v2.py`):
  - **Um pedido ao Claude por episódio** da série, com a transcrição dele, os 30 maiores picos de volume, as zonas
    proibidas, o jogo e o gênero do perfil e as regras do manual do editor (seções B3 e B4).
  - Cada momento volta com o **arco completo** (começo da situação → lance → fim da reação), nota, tipo (fail,
    clutch, susto...), clima (engraçado, épico...), título, contexto para a tela e o porquê. O Claude também diz
    os trechos que não devem entrar, e eles viram zonas proibidas.
  - **Conferência da resposta:** começo < lance < fim, de 12 a 90 s (mais só explicando), fora das zonas, sem um
    momento em cima do outro e com tipo/clima das listas. Se vier errado, o Studio pede de novo mostrando os erros.
  - Pede de 6 a 10 candidatos por hora de episódio (mais do que vai usar: a Fase 4 escolhe).
  - **Modelo por tarefa:** `mm_modelo_momentos` (`sonnet`) marca os momentos; `mm_modelo_roteiro` (`opus`) vai
    montar o roteiro na Fase 4. Até 2 episódios ao mesmo tempo. (Na tela de Configurações entram na Fase 10.)
  - **Sem o Claude Code** (ou se ele falhar): a nota vem dos picos de volume e da força da voz, não de quanto se
    fala, e nunca dentro das zonas.
  - Novo `docs/MANUAL MELHORES MOMENTOS.md` (o manual do editor do plano), que vai dentro dos pedidos e no
    instalador.
- **Fase 4 — duração, seleção e roteiro** (`videos_longos/roteiro_melhores.py`):
  - **O material manda na duração:** 2 min de vídeo por hora de gameplay (sem contar intro, despedida e outro),
    nunca mais que a soma dos momentos bons (nota 7+). Mínimo de 20 min só se houver material. Acima de 2 h, o
    Studio propõe Parte 1 / Parte 2 por episódios seguidos. O perfil da série pode fixar a duração.
  - **Pré-seleção:** de 1 a 5 momentos por episódio, no máximo 25% do vídeo para um episódio só e o dobro do
    tempo do vídeo em candidatos. Episódio sem momento bom fica de fora, com aviso.
  - **Roteiro pelo Claude** (`mm_modelo_roteiro`, com as regras B1, B2, B6, B7 e B9 do manual): ordem, um bloco por
    episódio com cartela "EP 3 · título", clímax, efeitos, música, Top 10, título e descrição (PT e EN),
    capítulos, ideias de thumb e Shorts. **A ordem dele vale.**
  - **Conferência do roteiro:** começa e termina com nota 8+, cada bloco abre com nota 7+, episódios em ordem,
    no máximo 1 momento sem progresso por bloco, tetos de efeitos (flash livre em série de terror; texto de impacto
    desligado), duração perto do alvo. Se vier errado, pede de novo com os erros.
  - **Sem o Claude:** o Studio monta um roteiro mais simples com as mesmas regras.
  - Capítulos calculados pelo Studio (um por episódio, o 1º em 00:00, cada um com 10 s ou mais).
  - A abertura com trailer (`mm_abertura`) existe, desligada, e avisa que as diretrizes não querem gancho.
  - O "analisar" da ponte agora vai até o roteiro e devolve a duração calculada.
  - Título sem modelo no perfil usa o modelo padrão do canal.
- **Fase 5 — bordas e cortes finos** (`autoedit/bordas.py`):
  - **Nunca mais começa ou termina no meio de uma palavra:** cada borda vai para a pausa mais perto (até 1 s). No
    meio de uma fala sem pausa, o momento estende até a próxima pausa (começa antes / termina depois).
  - Borda que já está numa pausa fica onde está (o setup e a reação sem fala também são jogo).
  - Vale para os momentos da série, para as versões Melhores momentos e Resumão do Auto-Edit e para um
    `edicao.json` já gravado do jeito antigo (os cortes "fora dos melhores" do episódio).
  - Dois momentos perto **de episódios diferentes** não viram um só (num vídeo juntado).
  - Predefinição nova **"Melhores (TV)"**: dentro de cada momento, só sai espera de verdade (3 s ou mais sem fala e
    sem ação); pausas naturais ficam.
  - `mm_jl_cut` (0,3 s) e `mm_respiro` (0,7 s) guardados para o render da Fase 6.
  - Os testes que provavam o defeito das bordas viraram testes de que ele está consertado.
- **Fase 6 — transições, identidade e o primeiro vídeo** (`videos_longos/transicoes.py`, `render_melhores.py`):
  - **O roteiro vira vídeo:** cada episódio vem do seu próprio arquivo, na ordem do roteiro. Pela ponte:
    `melhores_momentos_serie` com `"fazer": "gerar"`.
  - **Cartela na troca de episódio** ("EP 3 · título" sobre o próprio vídeo desfocado, 1,2 s) e **selo "EP 3"**
    pequeno durante o bloco, no canto longe da câmera.
  - **Entre dois momentos, L-cut:** o som do anterior continua 0,3 s por cima do próximo. Também existem o corte
    seco, o deslize rápido e o flash (só quando o roteiro marca).
  - **Dentro do momento** só sai espera de verdade: 3 s ou mais sem fala e com o som baixo.
  - **Identidade do canal num arquivo só** (`padrao/identidade_melhores.json`): fonte, cores e tamanhos.
  - **Continua de onde parou:** cada peça pronta fica guardada e não é refeita.
  - Som de transição da pasta `efeitos\transicao` (20 dB abaixo da voz). Pasta vazia: sai sem som e avisa.
  - Consertos nas fases anteriores, achados ao gerar o primeiro vídeo: a borda no meio de uma palavra ao lado de uma
    pausa longa pulava a pausa inteira e o momento perdia até 8 s ou sumia (Fase 5); e o roteiro sem o Claude podia
    deixar um episódio bom de fora (Fase 4: agora o melhor de cada episódio entra primeiro).
- **Fase 7 — trilha e volume** (`videos_longos/mixagem_longo.py`):
  - **Música só na hora certa** (modo `pontual`, o padrão): na cartela, no clímax, nas montagens e na ação sem fala,
    entre 10% e 25% do vídeo. Nunca começa no meio de uma frase. Os modos `cama` (o vídeo todo) e `nenhuma` existem.
  - **A música abaixa quando você fala** (pelos tempos das palavras, não pelo volume) e **some na hora da piada**.
  - **Escolha da faixa:** pelo clima, sem repetir em menos de 20 min e evitando as das 3 últimas séries
    (`musicas_usadas.json`, na pasta de trabalho). Pasta do clima vazia: usa a `geral` e avisa.
  - **Volume final no padrão do YouTube** (−14 LUFS, pico até −1,5 dBTP), medido no fim. Cada momento recebe UM ganho
    só: o silêncio antes do grito continua silêncio.
  - O **episódio normal** também sai nesse volume (`episodio_normalizar`; `false` = como era antes).
  - Diferente do plano, de propósito: o `loudnorm` do ffmpeg ficou de fora (com gritos, ele troca sozinho para o modo
    que achata o som) e o `sidechaincompress` também (voz e jogo estão na mesma faixa: ele abaixaria a música na ação).
- **Fase 8 — imagem e legendas** (`videos_longos/imagem_melhores.py`):
  - **Câmera em destaque:** na grande reação ela cresce até 45% da tela por 3 s, presa no canto dela (no máximo 1 a
    cada 3 min). **Zoom leve** de 8% (1 por minuto). **Câmera lenta** curta com silêncio, só no clímax e só onde não
    corta nenhuma fala.
  - **Tentativas repetidas viram montagem:** a 1ª quase inteira, as do meio com ~1 s cada e contador, a última inteira.
  - **Texto pequeno de contexto** embaixo do selo. Texto grande de impacto e legenda queimada vêm desligados.
  - **Legendas `.srt` em português e inglês** do lado do vídeo, já nos tempos finais (o inglês é traduzido pelo Claude).
  - Tudo se desliga no `config.json`.
- **Fase 9 — Top 10, Shorts e publicação** (`videos_longos/kit_serie.py`):
  - **Top 10 em contagem regressiva**, com a cartela "#10 · título" até "#1" (com menos de 10 momentos vira "Top 7";
    com menos de 5, não sai). O completo pode sair em **Parte 1 e Parte 2** quando passa do teto.
  - **O outro do canal entra uma vez só, no fim**, com transição suave.
  - **Sugestões de Shorts:** os momentos marcados entram no `cortes.json` do episódio deles, no fim da lista (nada do
    que já existia muda), e o link na descrição é o do vídeo completo da série. O episódio passa a aparecer em Shorts.
  - **3 ideias de thumb** em `thumbs_sugeridas\`.
  - **Publicar** monta um rascunho para cada vídeo da série (um por dia), com capítulos, thumb e as legendas `.srt`.
  - O projeto da série aparece em Vídeos longos com a trilha própria (momentos → roteiro → vídeos → agendado).
- **Fase 10 — telas** (interface nova; `interface_web/serie.py`, `web/serie.js`, `videos_longos/revisao_serie.py`):
  - Vídeos longos > **Melhores de uma série**: escolha a pasta da playlist, uma pasta com várias dentro ou uma série que
    já está nos projetos. **Várias séries entram numa fila** (um erro numa não para as outras).
  - **Revisão:** lista na ordem do vídeo, com ouvir (▶ toca só o trecho, com as bordas de agora), arrastar, trocar por um
    de reserva, ajustar começo e fim (nunca no meio de uma palavra), ligar e desligar efeitos, "Virar Short", cartela e
    música de cada episódio e **Desfazer**. O mapa mostra em vermelho o que é proibido (intro, despedida, outro). O
    contador mostra a duração de agora, o alvo e o material bom.
  - **Conferência antes de gerar:** se algo não segue o manual, o Studio mostra e pergunta ("Gerar mesmo assim").
  - **Perfil da série** e Configurações > "Melhores momentos de série".
  - No Studio de antes, a série aparece na lista e avisa que a revisão é na interface nova.
- **Fase 11 — aprender** (`videos_longos/aprendizado_serie.py`, `aprendizado_melhores.json` na pasta de trabalho): o
  Studio guarda o que você tirou e pôs na revisão (com o motivo, se escrever) e manda um resumo curto (até 1.500
  letras) nos pedidos das próximas séries. Botão **"Pedir ao Claude para ler a retenção"**: o Claude anota as quedas do
  gráfico do YouTube e o Studio descobre em qual momento foi cada uma.
- **Fase 12 — automação:** a ponte faz tudo o que a tela faz (`serie_abrir`, `serie_mudar`, `serie_nova`...), e "gerar"
  confere a lista antes (`mesmo_assim` para passar por cima). Manual em `docs/AUTOMACAO.md`.
- **Fase 13 — testes:** rápidos e de ponta a ponta com a playlist de amostra (intro, despedida e outro fora; um outro só,
  no fim; −14 LUFS; cartelas; Top 10). Também foi simulada uma série inteira (6 episódios
  de 10 minutos com voz sintética e o Claude escolhendo). Falta conferir com uma série de verdade.
- **Consertado na simulação:** com menos de 20 min de material bom, o vídeo saía curto demais (6 min bons viravam 2);
  agora usa tudo o que é bom. E a duração escrita no perfil da série vale sempre (antes, 10 min podiam virar 20).
- **Ficou de fora:** `mm_corte_pos_punchline_quadros` (corte 6 quadros depois da piada), porque a transcrição não dá o
  tempo da piada com essa precisão; e `mm_memes` (nunca foi pedido por padrão).
- O título da seção **1.19.3** tinha sumido deste arquivo na 1.19.4 (o texto dela ficava embaixo da 1.19.4); voltou.

## [1.19.4] - 2026-12-21

### Melhorias
- **Transcrição no processador com o modelo `large-v3-turbo` (antes `small`).** Medido no PC do canal (5 min de uma
  live): o `small` pulou um trecho inteiro da fala e errou nomes ("barrel todos" em vez de "Battle Toads"); o texto
  dele bateu só 52% com o do `large-v3-turbo`, que errou bem menos. O turbo demora mais, mas o Claude escolhe os
  cortes e a edição lendo esse texto. Quem ainda estava com o `small` do padrão antigo passa para o turbo sozinho
  (uma vez, ao abrir o Studio); quem escolheu o modelo na tela continua com o seu.
- **Configurações > Transcrição: escolher o modelo** ("Melhor texto" ou "Mais rápido"), sem abrir o `config.json`.
- A mesma medição confirmou a mudança da 1.19.2: com uma thread por núcleo físico (10 neste PC) a transcrição foi de
  28% a 35% mais rápida que com 12 (contando o Hyper-Threading), com o mesmo texto.

## [1.19.3] - 2026-12-20

### Melhorias
- **A análise da live ficou mais rápida, com o mesmo resultado.** O vídeo final continua sendo feito do original;
  só mudou a ordem e o jeito de fazer as contas:
  - **Começa junto com a transcrição:** no **Transcrever a live** (que já analisa depois), a versão leve do editor,
    a parte mais demorada da análise, começa ao mesmo tempo que a transcrição. Na placa NVIDIA, quem grava o vídeo é
    uma parte do chip separada da que roda o Whisper. Sem placa, continua como antes (o processador já está ocupado
    com o Whisper). Dá para mudar em `autoedit_versao_leve_junto` no `config.json` (`auto`, `sempre` ou `nunca`).
  - **Som, imagem e miniaturas ao mesmo tempo** (antes, uma depois da outra). A tela mostra as três numa linha só.
  - **As três partes do Claude ao mesmo tempo** (cenas, conversa e melhores momentos), também numa linha só.
  - **A imagem lê só as imagens que usa:** a análise olha 2 imagens por segundo, mas o ffmpeg decodificava as 30 e
    jogava 28 fora. Agora ele lê só os quadros-chave da versão leve (que são exatamente 2 por segundo). Nos testes,
    os cortes sugeridos saem idênticos.

### Por dentro
- `autoedit/base.py`: `em_grupo` (uma linha de andamento por grupo de etapas), `calado` (linha de fundo que não
  escreve na tela); `progresso` soma o que cada etapa já fez. `analisar.juntas` roda etapas ao mesmo tempo.
- `sinais_video.medir(..., so_quadros_chave=True)`; `proxy.VersaoLeveAdiantada` e `adiantar_durante_transcricao`.
  Testes: `testes/test_1_19_3.py`.

## [1.19.2] - 2026-12-20

### Novidades
- **Medir a velocidade da transcrição neste PC:** `python -m nucleo.medir_transcricao "video.mp4"` transcreve os
  primeiros 5 min com cada modelo e número de threads (`--modelos small,large-v3-turbo --threads logicos,fisicos`) e
  mostra o tempo, a velocidade (minutos de áudio por minuto), quanto levaria uma live de 9 h e quanto o texto bate
  com o da 1ª rodada. Não mexe em nenhum projeto; os textos ficam em `medicoes\` nos dados do app.
- **O Claude (Cowork) também mede pela ponte:** ação `medir_transcricao` (`docs/AUTOMACAO.md`). O resultado fica em
  `automacao/medicoes/` na pasta de trabalho, onde o Cowork enxerga.

### Correções
- **O log da transcrição diz onde ela roda de verdade.** Antes aparecia sempre "Carregando o modelo large-v3-turbo na
  placa de video..." (mesmo em PC sem placa NVIDIA) e só depois ele passava para o processador. Agora o Studio só
  tenta a placa se achar uma NVIDIA (CUDA) e escreve, por exemplo, "Carregando o modelo small no processador (CPU,
  4 threads, int8)". Com placa Intel (ex.: Iris) ou AMD, avisa que o Whisper não usa essa placa e que vai pelo
  processador (o faster-whisper só acelera com CUDA, que é só da NVIDIA).
- **Transcrição no processador: uma thread por núcleo de verdade e um ajuste para mudar.** Antes o Whisper usava
  o número de núcleos contando o Hyper-Threading (o dobro), que quase não ajuda. Agora o automático usa um por núcleo
  físico (o recomendado pelo CTranslate2) e dá para escolher em **Configurações > Transcrição** (`whisper_threads`
  no `config.json`; `0` = automático). Ver uns 50% de uso no Gerenciador de Tarefas é o esperado nesse caso.

### Por dentro
- `nucleo/whisper.py`: `_cuda_disponivel`, `placas_sem_suporte`, `nucleos_fisicos`, `threads_do_processador`.
- `transcrever.opcoes_do_whisper`: as opções do Whisper num lugar só (a medição usa as mesmas).
  Testes: `testes/test_1_19_2.py`.

## [1.19.1] - 2026-12-20

### Novidades
- **O Claude (Cowork) faz o Studio funcionar sozinho, sem clicar na tela.** Antes o Claude precisava "enxergar" e
  clicar nos botões, e se perdia (foi no "Adicionar live" em vez do "Juntar partes", abria a caixa de arquivos 6
  vezes...). Agora o Studio tem uma **ponte por arquivos**: enquanto ele está aberto, olha a pasta **`automacao`**
  dentro da pasta de trabalho. O Claude escreve um pedido (ex.: "junte os vídeos da pasta videos/Crash e transcreva"),
  o Studio faz e responde num arquivo, e o `automacao/estado.json` mostra tudo o que existe e o que está rodando.
  - Dá para pedir: juntar (uma pasta inteira, na ordem 01, 02, 03...), transcrever, analisar, escolher a versão do
    episódio (**Melhores momentos**, Resumão, Enxuto...), gerar o episódio e os Shorts, e **publicar** (sem a janela
    de revisão; o pedido de publicação fica num arquivo para o Claude seguir no YouTube Studio).
  - O próprio Claude do Cowork escolhe os cortes e a edição: o Studio grava o pedido com as regras e as diretrizes do
    canal, o Claude responde, e o Studio **confere** antes de gravar (se tiver erro, diz qual).
  - O que apaga coisas, abre janela do Windows ou muda configuração **não** funciona pela ponte (só na tela).
  - O manual para o Claude é gravado em `automacao/LEIA-ME PARA O CLAUDE.md` (o mesmo de `docs/AUTOMACAO.md`).
    No Cowork, é só dar acesso à pasta de trabalho, deixar o Studio aberto e pedir: *"Leia
    automacao/LEIA-ME PARA O CLAUDE.md e faça..."*.
- **Juntar partes: "Adicionar uma pasta inteira".** Escolhe a pasta e entram todos os vídeos dela, na ordem das partes.
  Antes a caixa do Windows só cabia 2 ou 3 nomes compridos por vez.
- **A caixa de escolher arquivos lembra a última pasta usada** (antes voltava sempre para `videos`).
- **Nome do vídeo juntado pelo que as partes têm em comum:** "01 - ESSE JOGO É BOM #1 - Crash Bandicoot N. Sane
  Trilogy" + "02 - ..." vira "Crash Bandicoot N. Sane Trilogy (completa)" (antes usava o nome da 1ª parte inteiro).
- **"Adicionar live" com 2 ou mais vídeos pergunta se são partes da mesma live** (e oferece juntar). Antes isso só
  acontecia em Vídeos longos; no Início ele transcrevia cada parte separada.

### Correções
- **"Depois de juntar, transcrever e analisar" não fazia nada na interface nova (1.19.0).** Juntava e parava. Agora a
  transcrição e a análise começam sozinhas quando o juntar termina.
- **Juntar vídeos com muitas partes:** a partir de umas 5 partes a lista ficava por cima do "Adicionar vídeos", do
  nome do vídeo final e da caixinha de transcrever. Agora a lista rola e o resto fica sempre visível.
- **Rodando agora:** a lista era desenhada de novo a cada 1,5 s e os botões "Detalhes" e "Parar" trocavam no meio do
  clique (o Claude e o leitor de tela às vezes não conseguiam apertar). Agora só o número e a barra mudam.
- Botões só com ícone (fechar, subir, descer, tirar...) ganharam nome para leitor de tela e automação.

### Por dentro
- `interface_web/automacao.py` (a ponte; liga e desliga junto com a janela do Studio, `janela.abrir_studio`).
- `acoes.rodar_script(..., depois=)`: o passo seguinte quando a tarefa termina bem (`Tarefa.seguinte` = id dele).
- `claude_pc.enviar(..., so_arquivo=True)` / `paginas.confirmar_revisao(..., so_arquivo=True)`: grava o pedido de
  publicação sem abrir o app do Claude nem copiar.
- `ordem_natural`, `nome_sugerido` e o novo `nome_das_partes` foram para `videos_longos/juntar.py` (sem tela).
- `docs/AUTOMACAO.md` vai no instalador (`build/montar_app.ps1`). Testes: `testes/test_1_19_1.py`.

## [1.19.0] - 2026-12-19

### Novidades
- **O Studio abre na interface nova, igual ao design "Grafite + Foco"** (cantos arredondados, cartões, laranja só
  no botão principal). Na 1.18.1 o Studio de sempre (Tkinter) só imitava o desenho; o Tkinter não consegue fazer
  igual. Agora o Studio inteiro abre nas telas em HTML (a mesma tecnologia do Início novo e do editor novo):
  - **Telas:** Início, **Shorts** e **Vídeos longos** (lista com busca à esquerda; à direita o projeto com as etapas,
    o botão laranja do próximo passo e todas as outras ações), **Publicação** (a fila, com seleção de vários, Ctrl+A,
    Delete, mandar de novo os com erro), **Reels e TikTok**, **Rodando agora** (cada tarefa com %, o que falta, ver
    detalhes, parar e responder pergunta) e **Configurações**.
  - **Janelas por cima da tela:** **Revisar os Shorts** (lista, vídeo em pé, a legenda linha por linha com quem fala;
    editar o texto, os tempos, censurar palavra, inserir e excluir linha, desfazer, salvar com Ctrl+S, renderizar de
    novo só aquele Short e publicar só ele), **Revisar antes de publicar** (título com contador do limite, data e hora,
    descrição, tags, playlist, série do episódio e thumb), **Juntar partes** (arrastar para mudar a ordem), **Excluir**,
    **Liberar espaço**, **Nova retrospectiva**, **Retrospectiva** (mudar a ordem, ajustar ±2 s, capítulo, trocar por
    outro momento, assistir o clipe) e **Contas do robô**.
  - **Avisos no canto** com botão (ex.: "3 Shorts gerados" → **Revisar**) e **perguntas** no mesmo estilo.
  - **Ao abrir**, faz o que o Studio de antes fazia: procura versão nova (e de hora em hora; aparece o botão laranja
    **Atualizar** na barra da esquerda), mostra as novidades depois de atualizar, avisa de pouco espaço e manda para a
    Lixeira os pacotes de vídeos no ar há 7 dias.
  - **Fechar com tarefa rodando** pergunta antes (fechar para as tarefas).
- **O Studio de antes continua lá:** botão **Studio de antes** embaixo, na barra da esquerda, para o que ainda só existe
  nele (Pessoas e cores da legenda, Marcar câmera, Predefinições do Auto-Edit, Mudar pasta de trabalho, Lote de Shorts,
  a timeline da legenda). Em **Configurações > Interface** dá para escolher **Abrir sempre no Studio de antes**. Sem o
  WebView2 do Windows, ou na primeira vez (escolher a pasta de trabalho), o Studio abre no de antes sozinho.

## [1.18.1] - 2026-12-19

### Novidades
- **O design novo ("Grafite + Foco") no Studio de sempre, não só na janela de teste.** Na 1.18.0 só a cor tinha
  mudado no Studio; o desenho aprovado só aparecia na janela "Início novo (em teste)". Agora ele está no Studio:
  - **Início refeito:** busca no topo (**Ctrl+K** acha live, Short, próximo passo ou tela), o **próximo passo** em
    letra grande com as etapas da live (Transcrito — Cortes — Shorts gerados — Revisados — Agendados) e o botão
    laranja de fazer, **Pular para o próximo**, o cartão **Depois** (os 3 seguintes, cada um com seu botão) lado a
    lado com o **Rodando agora** (% grande e barra), e embaixo os **próximos 7 dias** (hoje com borda laranja). Os
    cartões antigos (Vídeos para transcrever, Shorts para fazer, Vídeos longos) viraram essa fila de passos, na mesma
    ordem da interface nova (o que está mais perto de ir ao ar vem primeiro).
  - **Menu da esquerda:** quadradinho laranja **FZ** com o nome e a versão, item escolhido com fundo mais claro e
    faixa laranja, e o cartão **Espaço em disco** (GB livres e barra) em cima da versão.
  - **Shorts, Vídeos longos, Publicação e Reels e TikTok:** a lista fica num cartão com borda fina (como os do Início),
    o cabeçalho da lista no mesmo cinza do cartão, e o título de cada tela maior.
  - **Todas as janelas:** a barra de cima ganhou o **Voltar** como botão de verdade, o nome da janela em negrito e
    uma linha fina embaixo. Por dentro, cada parte virou um **cartão**: no **editor de vídeo** (lives, vídeo, lado
    direito e timeline), no **editor de legendas / revisar Shorts** (lista, vídeo, legenda e timeline), em **Publicar**,
    **Revisar a edição**, **Juntar partes**, **Nova retrospectiva**, **Retrospectiva** e nas janelas pequenas
    (**Excluir**, **Claude**, **Lote**, **Preparar lote**, **Reportar bug**).

### Por dentro
- `tema.py`: cores `PAINEL_2` (linha dentro de cartão) e `BORDA_TEXTO` (enfeite apagado), letra `F_PASSO` e os botões
  `Grande.Passo.TButton` / `Grande.Extra.TButton`. `F_TITULO` passou de 18 para 22.
- O Início do Studio usa a mesma conta dos próximos passos da interface nova (`interface_web/inicio.py`).
- `tema.virar_cartao(quadro)`: transforma um quadro já montado num cartão (fundo, borda, margem). O que estava com o
  fundo da janela dentro dele passa para o fundo do cartão; textos e caixas de marcar do ttk trocam para os estilos
  `Cartao.*`; o que aparece depois (linhas novas) é pintado quando aparece (`<Map>`).
- Juntar partes: rolar até a última parte vai até o fim de verdade (sobrava 1 pixel com o título maior).

## [1.18.0] - 2026-12-18

### Novidades
- **Cor nova: laranja-fogo.** O destaque do Studio (botão do próximo passo, aba escolhida, barras de andamento,
  item marcado nos menus) deixou de ser cinza claro e virou um **laranja puxado pro amarelo** (`#FF9F1C`), com a letra
  escura em cima para ler bem. O resto continua no cinza escuro.
- **Avisos sem amarelo.** Como o destaque agora é laranja, os avisos de atenção (ex.: "sem Short", "2 vídeos
  faltando") passaram de amarelo para um **vermelho bem claro**, para não parecerem um botão. Erro de verdade continua
  no vermelho de sempre, um pouco mais forte.
- **Início novo (em teste).** No Início, o botão **Início novo (em teste)** abre a tela Início da interface nova
  numa janela à parte, com o desenho escolhido ("Grafite + Foco"):
  - em cima, o **próximo passo** em letra grande (ex.: "Revisar os 8 Shorts de “Live 14/12”"), com as etapas da live
    e o botão de fazer. O Studio escolhe o que está mais perto de ir ao ar. **Pular para o próximo** mostra o seguinte;
  - **Depois**: o que vem em seguida (e o lote de Shorts parado, se tiver);
  - **Rodando agora**: a tarefa do Studio em andamento, com % e tempo que falta;
  - **Próximos 7 dias**: o que sai em cada dia; dia sem Short fica com a borda tracejada;
  - **Busca rápida** (`Ctrl+K`): digite parte do nome de uma live ou de um passo e aperte Enter;
  - o **espaço livre no disco** no menu da esquerda.

  Por enquanto, só a revisão da edição de uma live já analisada abre direto ali (no editor novo). Os outros passos
  ainda se fazem no Studio de sempre: o botão avisa isso.

### Por dentro
- O Studio grava o "Rodando agora" num arquivo pequeno (`rodando_agora.json`, em `%LOCALAPPDATA%\FamosoZora Studio`)
  a cada 4 s enquanto tem algo rodando, para a janela nova mostrar (`app/nucleo/rodando_agora.py`).
- A conta dos próximos 7 dias e a dos vídeos soltos saíram da tela antiga para lugares sem tela
  (`app/publicacao/semana.py` e `app/nucleo/projetos.py`), para as duas telas usarem a mesma.
- Testes novos: `testes/test_1_18_0.py`.

## [1.17.0] - 2026-12-18

### Novidades
- **Editor de vídeo novo (em teste).** Em **Vídeos longos**, botão direito numa live → **Editar no editor novo (em
  teste)**. É o começo da interface nova do Studio: mais bonita e mais fluida (a linha do tempo anda e dá zoom sem
  travar), numa janela à parte. Dá para trocar de versão (Padrão, Enxuto...), cortar, manter ou acelerar cada trecho,
  arrastar a borda de um trecho, desfazer (`Ctrl+Z`) e **salvar** (`Ctrl+S`). "Tocar como vai ficar" pula o que sai e
  acelera o que acelera. Ele grava no mesmo arquivo do editor de antes (e guarda a cópia de antes, como sempre) e
  pergunta antes de fechar sem salvar. Só abre live **já analisada**. O "Editar" de sempre continua igual e é o que
  tem tudo (marcadores, episódios, Criar Short daqui...): o novo vai ganhando essas partes nas próximas versões.
- **Por dentro:** a interface nova usa o **pywebview** (escolhido depois de testar a mesma tela também em Electron e
  Tauri: tudo continua em Python e ele usa o Edge WebView2, que já vem no Windows). O plano da troca, uma parte por
  versão, está em `docs/INTERFACE_NOVA.md`. Biblioteca nova no instalador: `pywebview`.

## [1.16.2] - 2026-12-18

### Correções
- **O Studio não abria se o menu da esquerda tinha ficado fechado** (erro "'Studio' object has no attribute
  'conteudo'", vindo da 1.16.1). Ao abrir, o menu tentava deslizar a tela ao lado antes de ela existir. Agora ele abre
  fechado, sem erro. Teste novo: `testes/test_1_16_0.py`.

## [1.16.1] - 2026-12-18

### Correções
- **Abrir e fechar o menu da esquerda deixava a tela cheia de pedaços pretos** (no Windows). A cada passo da
  animação a tela inteira ao lado era redesenhada num tamanho novo, e o Windows não dava conta. Agora a tela ao lado
  só desliza junto com o menu (inteira, sem redesenhar) e o tamanho certo é acertado uma vez só.
- **A lista de lives do editor (« e ») agora também desliza** do mesmo jeito, em vez de sumir de uma vez. Todo
  painel que abre e fecha usa a mesma animação (`app/interface/animacao.py`).

### Ajustes
- **Botão ☰ do menu mais destacado.** Agora é um quadradinho com fundo e borda (e fica mais claro com o mouse em
  cima), em vez de um símbolo solto ao lado do nome FamosoZora.

## [1.16.0] - 2026-12-18

### Novidades
- **Legenda dos Shorts ao vivo.** Na tela Revisar os Shorts, clicar numa fala leva o vídeo até ela, parado já mostrando
  a legenda. O que você digita na caixa **Editar a fala** (ou na lista, com duplo clique) aparece **no vídeo na hora**,
  sem esperar o Enter: "senhora" → "sem hora" e a tela já mostra "sem hora". Trocar de fala sem apertar Enter guarda o
  que você digitou (antes, se perdia sem aviso); o `Ctrl+Z` desfaz.
- **Tela mais limpa: as explicações viraram balões.** As frases de ajuda que ficavam escritas o tempo todo (o que cada
  cor da timeline quer dizer, "botão direito: ...", atalhos, "● = já analisada", nota e motivo do Short, a dica do
  rodapé) saíram da tela. Agora o texto que tem explicação fica **sublinhado**: pare o mouse em cima por uns **3
  segundos** e abre um balão com a explicação. Os botões também mostram o que fazem do mesmo jeito. Também saíram a
  coluna "Atenção" (a cor da linha já avisa), a palavra "Velocidade" e a fileira de cores embaixo da timeline (virou o
  balão **Cores**).
- **Menu da esquerda abre e fecha.** O botão **☰** no alto da barra lateral (ou `Ctrl+B`) fecha o menu: fica só a
  coluna dos símbolos (parado em cima de um, o balão diz o nome) e o resto da tela cresce para a esquerda, deslizando.
  Clicar de novo abre. O Studio lembra se você deixou aberto ou fechado.
- **Visual escuro todo em cinza.** Saiu o laranja: o fundo é cinza bem escuro, o botão do próximo passo e a aba ativa
  são cinza bem claro com letra escura, e o texto é branco / cinza claro, com mais contraste. No Windows 11 o Studio usa
  a fonte "Segoe UI Variable" (mais nítida); no Windows 10 continua a "Segoe UI".

### Correções
- **"Parar" não aparece mais como erro** (issue #29). Clicar em **Parar** numa tarefa mostrava "deu erro" e o botão
  de reportar bug. Agora mostra "parado" e avisa que o que já tinha terminado (ex.: a transcrição) fica salvo.
- **A análise que roda escondida agora aparece na aba Vídeos longos** (issue #29). Depois da transcrição (ou ao
  abrir o editor) a análise da live continua em segundo plano, mas não dava para achar onde ela estava. Agora a
  coluna **Situação** da live mostra "Analisando 23%" (atualiza a cada 3 s). Para acompanhar de perto: selecione a
  live e clique em **Editar (vídeo e cortes)**. O aviso ao fechar o editor também explica isso e lembra de não
  fechar o Studio enquanto ela roda.
- **Depois do Parar, o editor achava que a análise ainda rodava** (issue #29): o Studio agora confere se o
  programa da análise ainda existe, e o editor começa uma nova na hora.
- O editor mostra a % da análise com o peso de cada etapa (igual à tela da tarefa).
- Corrigido um erro do editor ao trocar de tela logo depois de fechar o player de vídeo ("libmpv core has been
  shutdown", no fim do registro da issue #29).

## [1.15.1] - 2026-12-17

### Correções
- **Transcrição de live longa: a % voltou a aparecer.** Numa live juntada (ex.: 14 h), o Studio mandava o áudio
  inteiro de uma vez para o Whisper, que passava muito tempo preparando tudo antes da primeira frase: a tela ficava
  sem % nenhuma e o PC usava vários GB de memória. Agora a live é transcrita em blocos de 30 min (o corte entre os
  blocos cai num silêncio, para não cortar uma palavra): a % aparece desde o começo e a memória fica sob controle.
  Vídeos curtos (até ~30 min) continuam como antes.
- **Análise da live: o "falta 11 h" estava errado.** A tela contava as 8 etapas da análise como se demorassem
  igual, mas a 1ª (a versão leve para o editor) é de longe a mais pesada. Agora cada etapa tem o seu peso e o tempo
  que falta fica bem mais perto do real.
- **Versão leve para o editor mais rápida com placa NVIDIA.** Antes só a gravação ia para a placa; ler e diminuir o
  vídeo ficavam no processador, que virava o gargalo numa live de 14 h. Agora tudo é feito na placa. Se a placa não
  aceitar, o Studio volta sozinho para o jeito de antes.

## [1.15.0] - 2026-12-17

### Novidades
- **Botão "Apagar tudo" na tela Publicação.** O "Limpar a lista" só esconde os vídeos (eles continuam em
  "Mostrar os escondidos"). O novo **Apagar tudo** tira de vez todos os vídeos da fila, inclusive os escondidos, os
  agendados e os que ainda estão na fila, e manda os pacotes de publicação deles para a Lixeira (libera espaço). Os
  vídeos em si continuam na pasta. Ele pede confirmação e avisa: não cancela nada no YouTube, os dias desses Shorts
  deixam de contar como ocupados e eles somem da aba Reels e TikTok.

### Correções
- **Juntar vídeos: lista com barra de rolagem.** Com muitas partes a lista cortava depois da 13ª e escondia o nome
  do arquivo e o botão **Juntar**. Agora a lista rola (barra e rodinha do mouse) e a parte de baixo fica sempre à
  vista.
- **Juntar vídeos: mudar a ordem ficou rápido e fluido.** Cada ↑ ↓ apagava e recriava todas as linhas (com as
  miniaturas): demorava. Agora as linhas são criadas uma vez só e só trocam de lugar. Ao **arrastar** (pela alça ≡,
  pela miniatura ou pelo nome) a parte acompanha o mouse na hora, e a lista rola sozinha perto da borda.
- **Juntar vídeos: ordem pelo número do nome.** As partes entravam em ordem alfabética ("Anor Londo #13" antes de
  "... - 01"). Agora entram pelo último número do nome (01, 02, ... 13, 17...). O nome sugerido também tira esse
  número ("Live - 01" vira "Live (completa)").

## [1.14.0] - 2026-12-16

### Mudanças
- **Título e descrição só em português (tradução em inglês desligada).** Até agora o Studio pedia ao Claude um
  título e uma descrição em inglês e mandava pôr como tradução em **Idiomas** no YouTube. Por isso quem usa o
  YouTube em inglês via o canal todo em inglês (o original sempre esteve em português). Agora a tradução vem
  **desligada**: nenhum pedido ao Claude pede inglês, o pedido de publicar manda **não** adicionar tradução, e os
  textos para postar (`textos_para_postar.txt`, `textos_episodio.txt`, `dados.txt`) ficam só em português.
  Para ligar de novo: **Configurações > Claude > "Pôr título e descrição em inglês como tradução no YouTube"**
  (ou `"traducao_ingles": true` no `config.json`).
- **Idioma do vídeo marcado como Português (Brasil).** O pedido de publicar agora manda o Claude escolher
  Português (Brasil) em "Idioma do vídeo" e em "Idioma do título e da descrição", em "Mostrar mais", para todo
  Short e vídeo longo. Assim o YouTube sabe que o original é em português.
- Os vídeos que já estão no ar continuam com a tradução em inglês: para tirar, abra o vídeo no YouTube Studio >
  **Idiomas** e apague a tradução em inglês.

### Novidades
- **Série completa: número do episódio e dia fixo.** A revisão do vídeo longo ganhou a linha **SÉRIE** (nome,
  episódio nº e dia fixo da semana). **Aplicar no título e na data** põe o número no fim do título
  ("A base gigante | Hytale #4"), agenda no próximo dia fixo e usa a playlist da série. O Studio lembra cada série:
  o próximo episódio já vem com o número seguinte, o dia, o horário e a playlist. Vale para episódio marcado como
  "Episódio de série" no editor (ou que já tem série).
- **O Short sai com o link do vídeo longo.** Ao publicar o episódio, o Studio pergunta se quer publicar os Shorts
  prontos junto. Se sim, eles entram na mesma revisão (um por dia, depois do episódio) e o Claude troca
  `[link do vídeo longo]` na descrição pelo link do episódio assim que agenda ele. Antes, quem publicava os Shorts
  antes do episódio ficava com o link do canal. O texto do TikTok e do Reels também recebe o link do episódio.
- **Limite de espaço e tela "Liberar espaço".** Uma live de 9 h vira uns 12 GB de projeto além da própria live
  (cópia leve do editor, episódio e Shorts), e nada avisava quando o disco estava enchendo: você só descobria quando
  faltava espaço. Agora o Studio tem um **limite** (padrão **150 GB**: projetos + lives originais) e um **mínimo de
  espaço livre no disco** (padrão **50 GB**, o que gerar o episódio de uma live de 9 h precisa). Ele confere ao abrir
  e quando termina de transcrever, gerar Shorts, gerar o episódio ou analisar a live. Passou: aparece no **Início**,
  em "Continuar", "Studio usando 162 GB (limite 150 GB) · disco com 38 GB livres" com **Depois** (esconde até o uso
  crescer mais 10%) e **Liberar espaço**, e um aviso no sino.
- **Tela "Liberar espaço"** (pelo aviso, por **Configurações → Espaço em disco** e pelo botão direito da lista de
  projetos): os projetos do mais antigo para o mais novo, com o último uso, a situação (publicado / agendado / não
  publicado) e caixinhas com o tamanho de cada parte (cópia leve do editor, episódio, Shorts, vídeo original,
  projeto inteiro). Já vem marcado o que o Studio sugere: primeiro a cópia leve e o que já foi publicado, e só por
  último a live original de projeto todo publicado. O que está na fila de publicação e ainda não saiu nunca vem
  marcado, e projeto com tarefa rodando fica travado. Tudo vai para a **Lixeira** (com os pacotes de publicação dos
  vídeos que já estão no ar); o espaço só volta quando você esvaziar a Lixeira do Windows.
- **Configurações → Espaço em disco:** os dois números (0 desliga) e o uso de agora ("Usando 132 GB · disco com
  41 GB livres"). No `config.json`: `limite_espaco_gb` e `espaco_livre_minimo_gb`.
- **O editor refaz a cópia leve sozinho.** A versão leve da live (`analise\proxy.mp4`) e as miniaturas da timeline
  podem ir para a Lixeira: quando você abre a live no editor, ele refaz as duas em segundo plano (sem mexer na análise
  nem na edição). Por isso o **Excluir → "Só o episódio gerado"** agora leva junto a cópia leve do editor (está
  escrito na opção): uns 4–6 GB a mais liberados por live.

- **Separador de episódios, parte 1 de 4: o motor (ainda sem botão).** Uma live grande às vezes rende vários
  episódios. A ideia: a live continua sendo editada **uma vez só** (os cortes do editor, do Auto-Edit e do Claude
  valem para a live inteira) e a divisão em episódios é só uma lista de "do minuto X ao minuto Y" da live, guardada
  no `edicao.json` (campo novo `episodios`). Assim, mudar onde um episódio termina **não desfaz nenhum corte**.
  - Cada episódio sai na sua pasta, `episodio\ep1\`, `episodio\ep2\`... com o vídeo, o `episodio.json` e o
    `textos_episodio.txt` (título, descrição, tags e capítulos **dele**). Todos ganham o outro no fim. Nada é
    colocado no começo dos episódios seguintes: cada um começa direto no ponto da divisão.
  - O Studio gera um episódio de cada vez e dá para gerar **só um** (por exemplo, depois de mudar o título dele):
    o vídeo antigo daquele episódio vai para `antigos\` e os outros ficam como estavam.
  - **Continuar de onde parou** funciona por episódio (cada um tem os seus pedaços em `episodio\_temp\epK\`). Ao
    abrir, o Studio continua o episódio certo. Se o plano mudou depois que o app fechou no meio, os pedaços que não
    mudaram são aproveitados em vez de feitos de novo.
  - Ao gerar uma live dividida, o episódio único que tinha sido gerado antes (da live inteira) vai para
    `episodio\antigos\`, para o Publicar não pegar o vídeo velho. Episódio que ficou vazio (tudo dele foi cortado)
    dá um aviso claro. A barra da tarefa mostra "Episódio 2 de 4" e anda do começo ao fim de todos.
  - Pedir de novo a "Edição do Claude" não apaga a divisão.
  - Live sem divisão (todas, por enquanto): **nada muda**, continua tudo em `episodio\` como sempre.
  - Ainda não tem tela: o botão "Separar em episódios" (com a sugestão do Claude) e a lista para assistir, aprovar,
    juntar e dividir chegam nas próximas partes.
  - Arquivos: `videos_longos/episodios.py` (novo: ler, consertar, dividir, juntar e mover a divisa; achar um bom
    ponto para dividir, dentro de um corte ou numa pausa entre palavras; duração final de cada episódio),
    `videos_longos/pedido_edicao.py` (`montar_plano(..., intervalo=)` e `restringir`: o plano de um episódio só),
    `videos_longos/editar_episodio.py` (`--episodio K`), `videos_longos/retomar.py`, `interface/janela_principal.py`,
    `interface/tela_tarefa.py`, `publicacao/rascunhos.py`. Testes novos: `testes/test_episodios.py`.
- **Separador de episódios, parte 2 de 4: o Claude sugere onde dividir (ainda sem botão).**
  - O Studio manda para o Claude a transcrição **só do que fica** depois dos cortes (com os tempos da live, uma marca
    a cada 15 min do vídeo editado e um aviso onde saiu muita coisa), a duração final prevista e os **melhores
    momentos** da análise. O Claude divide **pelo contexto** (missão terminou, mudou de objetivo, pausa e volta,
    trocou de jogo, chegou alguém; uma segunda apresentação no meio da live é um ótimo lugar) e escreve, para cada
    episódio, o título, a descrição, as tags, os capítulos e o **motivo** da divisão. Cada episódio tem que começar
    de um jeito que faça sentido sozinho e terminar num desfecho.
  - **Sem duração certa:** quem manda é o contexto. Só um aviso quando um episódio fica curto demais (menos de 10 min
    de vídeo editado), com a sugestão de juntar com o vizinho. Dá para mudar o limite em
    `episodios_duracao_min_min` no `config.json` (`0` desliga o aviso).
  - Live grande vai em partes (ao mesmo tempo, como na Edição do Claude) e, no fim, um pedido só com os textos de todos
    os episódios, para o Claude ver a série inteira junta.
  - Cada divisão do Claude "gruda" num corte que já sai (a emenda fica invisível) ou numa pausa entre falas.
    Nenhum episódio vem aprovado: você confere tudo antes.
  - **Sem o Claude:** o Studio só **sugere** lugares para dividir (os cortes e os silêncios maiores, no ponto exato da
    troca de cena se tiver uma perto), sem dividir nada sozinho.
  - Lives que já foram editadas: a sugestão parte dos cortes que já estão lá. Se o som do jogo ainda não foi medido
    (ele é medido no Gerar), o Studio avisa que as durações são aproximadas.
  - A cópia de segurança fica em `edicao.antes_de_dividir.json` (a `edicao_anterior.json` da Edição do Claude não é
    mexida).
  - Enquanto o botão não chega, dá para testar pelo comando
    `python -m videos_longos.dividir_com_claude "<pasta do projeto>"` (com `--sinais`, só as sugestões sem o Claude).
  - Arquivos: `videos_longos/dividir_com_claude.py` (novo), `videos_longos/episodios.py` (avisos de episódio curto),
    `nucleo/comum.py` (ajuste novo). Testes novos: `testes/test_dividir_com_claude.py`.
- **Separador de episódios, parte 3 de 4: os botões no editor e na aba Vídeos longos.**
  - **Editor:** a coluna da direita ganhou duas abas, **Cortes** (o que já existia; a "Versão da edição" foi para
    dentro dela) e **Episódios**. Na aba Episódios: **Separar em episódios** (pede a divisão ao Claude; sem o Claude
    no PC, os lugares bons para dividir aparecem em amarelo na linha do tempo), a lista com a **duração final** de
    cada episódio (já sem o que sai), o **título** (dá para editar), o **motivo** que o Claude deu, **▶ Assistir este
    episódio** (toca como vai ficar, só aquele pedaço, e para no fim), **Aprovar**, **Juntar com o próximo**,
    **Dividir aqui** (no ponto onde o vídeo está), **Pedir de novo ao Claude**, **Gerar os aprovados** e **Gerar só
    este**.
  - **Linha do tempo:** faixa nova embaixo de todas, com "Ep 1", "Ep 2"... em cores diferentes (✓ = aprovado). A
    divisa entre dois episódios **dá para arrastar** e gruda na borda dos cortes (com Alt, não gruda), nos três modos
    (Tudo, Editado e Só os cortes). Clicar num episódio escolhe ele na lista. O botão direito tem as mesmas ações.
  - Tudo entra no **Ctrl+Z** e é salvo sozinho no `edicao.json`, como os cortes.
  - **Gerar os aprovados** gera, um de cada vez e num processo só, os aprovados que ainda não foram gerados ou que
    mudaram. Mudou a divisa de um episódio já gerado: ele aparece como **"gerar de novo"** (o vídeo antigo vai para
    `antigos\` quando gerar). Live com um episódio só: tudo igual a antes ("Gerar o episódio").
  - Aviso de episódio curto (menos de 10 min editados) na própria aba, com a sugestão de juntar.
  - **Aba Vídeos longos:** live separada em vários episódios mostra a trilha
    `Transcrito → Analisado → Cortes revisados → Episódios aprovados (2/4) → Gerados (1/4) → Agendados (0/4)` e o
    cartão lista cada episódio (duração, título, aprovado, gerado). Com um episódio só, igual a hoje.
    "Assistir" abre o primeiro episódio já gerado; "Publicar" avisa que publicar cada episódio vem na próxima etapa.
  - Arquivos: `editor/painel_episodios.py` (novo: a aba Episódios), `editor/estado.py` (a divisão no "cérebro" do
    editor), `editor/timeline.py` (faixa de episódios), `editor/janela_editor.py`, `videos_longos/episodios.py`
    (`situacao_gerados`), `nucleo/etapas.py`, `nucleo/projetos.py`, `interface/aba_videos_longos.py`,
    `interface/tema.py` (cores da faixa). Testes novos: `testes/test_editor_episodios.py` e
    `test_editor_separa_em_episodios` (tela).
- **Separador de episódios, parte 4 de 4: publicar cada episódio.**
  - **Publicar** numa live separada abre a revisão com **um rascunho para cada episódio gerado** que ainda não foi
    publicado: título, descrição, tags e capítulos de cada um (sem título próprio: "título da live (parte N)"),
    **um por dia**, depois dos episódios desta live que já estão na fila. Episódio de série: os números saem
    seguidos (#7, #8, #9).
  - Episódio que mudou depois de gerado não entra: aparece o aviso "gere de novo antes de publicar".
  - **Shorts junto:** cada Short sai **depois do episódio que tem o trecho dele** e leva o **link desse episódio**
    (não o do episódio 1). Episódio já no ar: o link dele entra direto. Sem o episódio junto e sem link: o do canal.
  - As listas mostram **"Ep 2 de 4"** na frente do título: a revisão, a tela Publicação, a semana do Início e o
    pedido que vai para o Claude.
  - O `projeto.json` guarda cada episódio publicado em `episodios_publicados` (`{id: {horario, link, numero,
    total}}`). O campo antigo `episodio_publicado` (um episódio só) continua sendo lido e gravado.
  - A trilha, o cartão e o Início contam os episódios: "2 de 4 episódios gerados, 1 agendados: publique os
    prontos". O texto em inglês da live inteira não vai mais para cada episódio (só o do próprio episódio, se tiver).
  - Arquivos: `publicacao/rascunhos.py` (`rascunhos_de_longos`, `publicados`, `episodio_do_short`), `publicacao/fila.py`
    (`rotulo_episodio`, `titulo_na_lista`), `publicacao/pacote.py`, `interface/janela_principal.py`,
    `interface/janela_publicar.py`, `interface/pagina_publicacao.py`, `interface/pagina_inicio.py`,
    `interface/aba_videos_longos.py`, `nucleo/projetos.py`, `videos_longos/episodios.py`. Testes novos:
    `testes/test_publicar_episodios.py` e `test_publicar_live_separada_em_episodios` (tela).
- **Retrospectivas, parte 1 de 2: o motor.** Uma retrospectiva junta os melhores momentos de
  várias lives (uma série inteira, as lives que você escolher ou as de um período) num vídeo só.
  - **Não transcreve nem analisa de novo:** usa os melhores momentos que cada live já tem (a nota de 1 a 10 que o
    Claude deu no "Analisar a live"). O Claude olha só a **lista resumida** de todos os momentos (uma linha por
    momento: episódio, tempo, duração, nota, título), escolhe pela duração que você pedir (20, 40 ou 60 min), em
    ordem cronológica, e escreve título, descrição, tags e capítulos (por episódio ou por tema).
  - **Sem o Claude:** escolhe pelas notas. Nos dois jeitos, toda live entra com pelo menos um momento (se couber) e
    nenhuma passa de ~35% do vídeo, para não ficar tudo de uma live só. O que não entrou fica guardado como
    **sobra**, para trocar depois.
  - **Lives antigas baixadas do YouTube** (o Studio não baixa nada): cada vídeo vira uma fonte leve, que só é
    transcrita e ganha os melhores momentos (sem versão leve, imagem, miniaturas nem cenas), em lote. O número do
    episódio vem do nome do arquivo ("GTA SA #12" = 12). Um erro num vídeo não para os outros.
  - **O vídeo:** cada clipe é cortado da live original dele e convertido para o mesmo tamanho e FPS (lives de
    resoluções diferentes ganham barras pretas, sem esticar). Os silêncios mortos de dentro de cada clipe saem
    (como no "Melhores momentos"), há uma transição curta entre um clipe e outro, **nada escrito na tela** (o
    episódio de origem vai só nos capítulos), o outro no fim e os capítulos dentro do `.mp4`. Se o Studio fechar no
    meio, ele continua de onde parou.
  - Arquivos novos: `videos_longos/compilacao.py` (fontes, escolha, `compilacao.json`), `videos_longos/preparar_fontes.py`
    (transcrever + melhores momentos em lote), `videos_longos/gerar_compilacao.py` (o vídeo). Teste novo:
    `testes/test_compilacao.py`.
- **Retrospectivas, parte 2 de 2: a tela.** Agora dá para fazer uma retrospectiva pelo Studio.
  - **Vídeos longos > Nova retrospectiva** (abre dentro do Studio, como o "Juntar vídeos"): dê um nome, escolha a
    duração (20, 40 ou 60 min, ou escreva outra) e de onde vêm os momentos: **uma série**, **as lives que você
    marcar**, **um período** (de/até) ou **vídeos baixados do YouTube** (vários arquivos ou uma pasta; o número do
    episódio vem do nome e dá para trocar). A lista mostra o que já está pronto e o que o Studio vai preparar antes.
    **Montar** prepara o que falta e pede ao Claude a lista de clipes, escondido (acompanhe em "Abertas agora").
  - **Revisão da lista:** cada clipe com a miniatura do momento, o episódio, a nota e a duração; a **duração total**
    fica sempre à vista. Dá para **assistir o clipe**, **arrastar pela alça ≡** (ou ↑ ↓) para mudar a ordem,
    **tirar**, mexer no **começo e no fim (2 s por clique)** e, no botão direito, **trocar por um momento de
    reserva**, dar ou tirar o **nome do capítulo**. Tudo é gravado na hora. **Gerar a retrospectiva** faz o vídeo.
  - **Publicar:** a retrospectiva é um vídeo longo como os outros (botão laranja; título, descrição e tags já vêm do
    Claude). Os Shorts continuam apontando para o episódio de onde vieram.
  - Na aba Vídeos longos a retrospectiva tem a sua trilha (**Lista de clipes → Vídeo gerado → Agendado**). Se a lista
    mudar depois de gerar, ela pede para gerar de novo. As lives baixadas aparecem só em Vídeos longos, como
    **"Fonte de retrospectiva"** (não entram na aba Shorts nem nos cartões de transcrever do Início).
  - O Studio não deixa montar ou gerar a mesma retrospectiva duas vezes ao mesmo tempo.
  - O botão "Juntar vídeos (partes da live)" virou só **"Juntar vídeos"** (com o botão novo, a aba não cabia numa
    tela de 1366x768).
  - Arquivos novos: `interface/janela_nova_retrospectiva.py` e `interface/janela_retrospectiva.py`. Mudaram:
    `interface/aba_videos_longos.py`, `aba_base.py`, `aba_shorts.py`, `pagina_inicio.py`, `tela_tarefa.py`,
    `janela_principal.py`, `utilidades.py`, `nucleo/projetos.py`, `nucleo/etapas.py`, `nucleo/miniatura.py`,
    `publicacao/rascunhos.py`, `videos_longos/compilacao.py` (`--preparar`), `videos_longos/preparar_fontes.py`
    (`preparar_da_compilacao`). Testes novos em `testes/test_compilacao.py` e `testes/test_telas.py`.

### Só para quem mexe no código (o app não muda)
- **Espaço em disco:** `app/nucleo/espaco.py` (a conta, sem tela), `app/interface/janela_espaco.py` (a tela) e
  `python -m autoedit.proxy <pasta>` (refaz só a cópia leve). Testes novos: `testes/test_espaco.py` e
  `test_liberar_espaco_aviso_tela_e_lixeira` (telas). Detalhes em `docs/ARQUITETURA.md`, "Espaço em disco".
- **Testes das telas não mexem mais no `app/padrao/config.json`.** No modo desenvolvedor, clicar numa caixa de marcar
  das Configurações durante o teste gravava no arquivo do repositório; agora o teste usa uma pasta temporária.
  Testes novos: `testes/test_serie_e_link.py` e `test_publicar_episodio_com_os_shorts_serie_e_link`.
- **`CLAUDE.md` mais leve.** Ele tinha 236 linhas, lidas inteiras pelo Claude em toda conversa. Agora tem ~90: as
  regras, o resumo do app, as regras do código que valem para tudo, os testes e as armadilhas. O mapa detalhado de
  cada parte foi para o **`docs/ARQUITETURA.md`** (novo), que o Claude lê só quando vai mexer naquela parte. Assim
  cada conversa começa mais rápido e o Claude se confunde menos. Nenhuma informação foi apagada, só mudou de lugar.
- **Comando `/lancar-versao`** (`.claude/skills/lancar-versao/SKILL.md`, novo): o passo a passo de lançar uma versão
  (revisar os bugs reportados pelo app, subir o número, fechar o CHANGELOG, rodar ruff e testes, esperar o seu "pode",
  push, fechar as issues). Antes isso dependia de o Claude lembrar de tudo.
- **Conferência automática do código** (`.claude/hooks/conferir_codigo.py`, novo, ligado em `.claude/settings.json`):
  no fim de cada resposta do Claude, se algum `.py` mudou, roda o ruff (o mesmo que o GitHub confere). Se achar erro,
  o Claude conserta na hora, em vez de você descobrir só quando o GitHub barrar a versão. Só lê o código, não mexe
  em nada. O `black` ficou de fora de propósito: ele reformataria 34 arquivos antigos.
- **Permissões do Claude** (`.claude/settings.json`, novo): liberados sem perguntar só os comandos que leem ou
  conferem (testes, ruff, `git status`/`diff`/`log`, ler as issues). Bloqueada a leitura do `.env`, de arquivos com
  "token" no nome e do `ajustes.json`. O `.claude/settings.local.json` (ajustes de cada PC) fica fora do GitHub.

## [1.13.0] - 2026-12-02

Versão de **design**: as telas mostram onde cada live está e o que falta, sem botão repetido. Nada mudou no jeito de
gravar os arquivos nem no que cada botão faz; mudou como as coisas aparecem.

### Novidades
- **Trilha de etapas nas abas Shorts e Vídeos longos**. Antes, o painel da direita tinha 5 botões numerados ("PASSO A PASSO") que faziam o mesmo que o botão laranja e o botão direito (três jeitos de fazer a mesma coisa), e nenhum mostrava onde o projeto estava. Agora o cartão do projeto selecionado mostra as etapas:
  - **Shorts:** Transcrito → Cortes → Shorts gerados → Revisados → Agendados (com "2/3" do lado de quantos já foram);
  - **Vídeos longos:** Transcrito → Analisado → Cortes revisados → Episódio gerado → Agendado;
  - ✓ verde = feito · ● laranja, em negrito = a etapa de agora · ○ cinza = ainda falta;
  - **clicar numa etapa feita faz ela de novo** (com a mesma pergunta de sempre), e embaixo fica **um botão laranja só**, o do próximo passo. Com os Shorts todos revisados, ele vira "Publicar os Shorts";
  - um Short conta como **revisado** quando foi mexido no editor (legenda ou edição) ou já foi mandado para agendar, e como **agendado** quando já tem horário no YouTube ou está na fila de publicação;
  - com nada selecionado, a trilha some e o botão vira "Adicionar live";
  - **"+ Adicionar live"** fica sempre no topo das duas abas. Na aba Vídeos longos, o **"Juntar vídeos"** também foi para o topo;
  - na aba Vídeos longos, "Transcrever a live" (botão laranja e trilha) transcreve a live selecionada, em vez de pedir para escolher o arquivo;
  - os avisos que falavam em "passo 1, 2, 3" agora falam o nome da etapa.
  - Arquivos: `interface/trilha.py` (novo, o desenho), `nucleo/etapas.py` (novo: as etapas e os números de cada projeto, com um cache que só lê de novo o arquivo que mudou), `nucleo/projetos.py`, `interface/aba_base.py`, `interface/aba_shorts.py`, `interface/aba_videos_longos.py`. Testes novos: `testes/test_1_13_0.py` e `testes/test_telas_1_13_0.py`.

- **Cartão do projeto com números de verdade**. Antes, na aba Vídeos longos, o cartão mostrava sempre a mesma frase ("O Auto-Edit sugere os cortes..."), para toda live. Agora:
  - **Vídeos longos:** duração original → final prevista (com os cortes de agora), sugestões de corte revisadas ("4 de 9"), se o outro do final foi encontrado, e quando o episódio foi gerado ou para quando está agendado;
  - **Shorts:** quantos foram gerados, revisados e agendados, e o próximo dia que um Short vai ao ar (ou o aviso de que não tem nenhum agendado);
  - **aba Shorts com uma coluna "Situação"** (o próximo passo) no lugar de "Etapa" e "Status", que diziam a mesma coisa;
  - os números vêm da lista de projetos, que guarda o que leu e só lê de novo o arquivo que mudou (a lista atualiza a cada 4 s; antes a coluna "Edição" relia o `edicao.json` inteiro a cada redesenho).
  - Arquivos: `nucleo/etapas.py`, `interface/aba_shorts.py`, `interface/aba_videos_longos.py`, `interface/aba_base.py`.

- **Início novo**:
  - **"Continuar" no topo**, no lugar das perguntas que pulavam sozinhas ao abrir o Studio: "Lote de Shorts parado: 2 vídeos faltando [Descartar] [Continuar]" e "Episódio pela metade: ... [Descartar] [Continuar]". A **versão nova do Studio** também vira um item daí ("Ver e atualizar" / "Depois"), em vez de abrir a tela de novidades sozinha (o botão "Atualizar" da barra da esquerda continua igual). O episódio que está sendo gerado agora não aparece como "pela metade";
  - cartão **"Rodando agora"**: cada tarefa e o lote, com o nome, a etapa ("Mosaicos da imagem — parte 2 de 7"), a barra, a % e o tempo que falta. Clicar abre a tarefa (ou a tela do lote). Sem nada rodando, ele some;
  - **faixa dos próximos 7 dias** no lugar da lista "Próximos agendamentos": um quadrado por dia com o Short do dia (miniatura, hora e título) e o episódio, se tiver. **Dia sem Short fica vazio, com borda tracejada**, e o topo diz quantos dias estão sem Short;
  - a dica "arraste um vídeo" só aparece enquanto não existe nenhum projeto;
  - os 3 cartões de pendências ficaram lado a lado (os nomes compridos não passam mais por cima do texto do lado).
  - Arquivos: `interface/pagina_inicio.py`, `interface/janela_principal.py` (`itens_para_continuar`, `continuar_lote`, `nao_retomar_episodio`; o "perguntar ao abrir" saiu), `nucleo/progresso.py` (novo: lê a etapa, a % e o tempo que falta das linhas que os programas já escrevem), `nucleo/miniatura.py` (`miniatura_do_video`, guardada em `%LOCALAPPDATA%\FamosoZora Studio\temp\miniaturas`), `interface/utilidades.py` (`imagem_do_video`), `interface/tela_tarefa.py`.

- **Tela "Tarefa" mais amigável** (a que aparece quando transcreve, gera os Shorts, gera o episódio...):
  - em cima, grande: o que está fazendo ("Transcrevendo — parte 2 de 3"), a porcentagem, a barra e quanto tempo falta;
  - o texto do programa ficou recolhido em "Ver detalhes ▸" (abre sozinho quando dá erro);
  - quando termina: ✓ verde e os botões do que fazer depois (Revisar os Shorts, Assistir o episódio, Ver na aba Shorts, Abrir a pasta);
  - quando dá erro: ✗ vermelho, a frase do erro em português (disco cheio, arquivo aberto em outro programa, falta de memória...) e o botão "Reportar bug";
  - a tarefa que deu certo sai sozinha de "Abertas agora" depois de 10 minutos (as que deram erro ficam até você fechar).
  - Arquivo: `interface/tela_tarefa.py` (`frase_principal`, `frase_do_erro`, `acoes_depois`).

- **Sino com os últimos avisos**: os avisos do canto ("Short renderizado", "deu erro"...) continuam iguais, mas agora
  ficam guardados (os últimos 30). O "🔔 Avisos" na barra da esquerda, embaixo de "Abertas agora", mostra quantos são
  novos (fica vermelho se algum for erro); clicar abre a lista com a hora e a cor de cada um. Abrir a lista marca tudo
  como lido. A lista fica só na memória: some quando o Studio fecha.
  - Arquivos: `interface/notificacao.py` (`HISTORICO`, `guardar`, `nao_lidos`, `marcar_lidos`), `interface/janela_avisos.py` (novo), `interface/janela_principal.py` (`_montar_sino`, `atualizar_sino`, `abrir_avisos`).

- **Revisão antes de agendar mais fácil de conferir** (a tela "Revisar antes de publicar"):
  - a miniatura do vídeo (um quadro dele) fica ao lado do título, com o botão "▶ Assistir" para ver antes de mandar;
  - na lista da esquerda aparece o dia e a hora de cada vídeo ("qui 03/12 às 12:00 · título");
  - o título com mais de 100 letras (o limite do YouTube) fica em destaque: o contador em vermelho e negrito, uma frase
    dizendo quantas letras passou e o vídeo fica vermelho na lista também.
  - O selo "não revisado" do plano **não entrou**: o Studio não guarda se um Short foi aberto no editor (só se foi
    salvo), então não dá para saber com certeza quais "nunca foram abertos".
  - Arquivo: `interface/janela_publicar.py` (`mostrar_miniatura`, `assistir`, `contar`).

- **Juntar vídeos dentro do Studio** (era uma janela à parte, de tema claro, feita em PowerShell):
  - a tela nova mostra as partes com miniatura e duração; dá para arrastar pela alça ≡ (ou usar ↑ ↓) para acertar a
    ordem, escolher o nome do arquivo final (o Studio sugere "Live de sábado (completa)") e ver a duração total;
  - o botão laranja "Juntar" usa o mesmo jeito de antes (partes iguais: só emenda, sem perder qualidade; diferentes:
    recodifica no formato da parte 1), nunca mexe nos originais e nunca sobrescreve outro arquivo. Roda em
    "Abertas agora", com a % e o tempo que falta;
  - quando termina: "Transcrever e analisar agora" num clique (ou já transcreve sozinho, se a caixinha estiver marcada);
  - soltar 2 ou mais vídeos na aba Vídeos longos pergunta "São partes da mesma live?" → "Juntar e transcrever" ou
    "Cada um é uma live".
  - A janela antiga (`videos_longos/juntar_videos_gui.ps1`) ainda vem no app nesta versão, mas nenhum botão abre mais
    ela. **Ela sai na próxima versão.**
  - Arquivos: `interface/janela_juntar.py` (novo), `videos_longos/juntar.py` (novo), `interface/aba_videos_longos.py`
    (`juntar`), `interface/janela_principal.py` (`criar_projetos`), `interface/tela_tarefa.py`.

### Mudanças
- **Letra mínima 9 e contraste mínimo 4,5:1 em todo o app**. Antes tinha letra tamanho 7 e 8 no editor e na linha do tempo, e textos quase invisíveis (o "F11 tela cheia · Ctrl+1..6" do rodapé da barra lateral tinha contraste 1,24:1). Agora:
  - todas as letras vêm de uma escala só no `interface/tema.py` (`F_TITULO`, `F_SUBTITULO`, `F_TEXTO`, `F_PEQUENA` (a menor, 9), `F_NUMERO` para % e tempo, `F_MONO` só para o texto do programa). Nenhum outro arquivo monta fonte na mão;
  - todas as cores também ficam no tema, inclusive as da linha do tempo do editor (`TL_MANTIDO`, `TL_CORTE`, `TL_SUGESTAO`...), as cores sugeridas para as pessoas da legenda (`FALANTES`), o fundo do texto da tela Tarefa (`TERMINAL_FUNDO`) e o retângulo do "Marcar câmera";
  - o cinza das dicas ficou um pouco mais claro, o vermelho de erro também (o botão de excluir usa um vermelho mais escuro, com letra branca) e o laranja das letras (`LARANJA_TEXTO`) ficou um tom mais claro que o do botão. Um teste novo calcula o contraste de cada par letra/fundo e falha se algum ficar abaixo de 4,5:1;
  - regra das cores anotada no topo do `tema.py`: **laranja** = ação principal, **verde** = deu certo, **vermelho** = erro, **amarelo** = atenção. Os marcadores da linha do tempo (Short, capítulo, nota, troca de música, efeito) eram amarelos e ficaram lilás;
  - **emoji só nos menus de botão direito**, sempre o mesmo para a mesma ação (tabela `ICONES` no tema: 📁 pasta, 🗑 excluir, ✨ Claude, 🎙 transcrever, ▶ assistir...). Os botões perderam o emoji ("Salvar (Ctrl+S)", "Gerar o episódio", "Analisar a live", "Limpar a lista"...);
  - espaços padrão `ESP_P` (4), `ESP_M` (8), `ESP_G` (16) e `ESP_XG` (24);
  - a tela **Marcar câmera** era a única com o visual claro do Windows: agora segue o tema (fundo escuro, botão laranja "Confirmar").
  - Arquivos: `interface/tema.py` e quase todas as telas de `interface/` e `editor/` (só troca de nome de cor e de fonte). Teste novo: `testes/test_1_13_0.py`.
- **Editores mais limpos**:
  - editor do vídeo longo: o aviso amarelo fixo "Estilo TV: pausas naturais..." virou a dica que aparece ao passar o
    mouse na predefinição; a lista de lives da esquerda recolhe no « (e volta no »), e o Studio lembra a escolha;
  - um seletor só **"Ver: Tudo · Editado · Só os cortes"** no lugar de "Assistir: Original · Prévia do resultado · Só o
    que vai sair" + a caixinha "Como ficou" (que fazia quase o mesmo). Tudo = toca tudo; Editado = a linha do tempo já
    sem o que sai e o vídeo pulando os cortes (o antigo "Como ficou" + "Prévia"); Só os cortes = toca só o que vai sair;
  - barra de cima: o nome e a predefinição à esquerda; à direita só as ações ("Analisar a live", "Gerar o episódio").
    "Episódio de série" foi para cima da lista de sugestões e "? Atalhos" para o canto de baixo;
  - editor de Shorts: na lista da esquerda, a situação de cada Short com ícone: ✎ editado, ⟳ mudou depois de gerar
    (precisa renderizar de novo), 📅 agendado para o dia.
  - Arquivos: `editor/janela_editor.py` (`VER`, `_mudou_ver`, `recolher_lives`), `interface/editor_legendas.py`
    (`rotulo_na_lista`, `mudou_depois_de_gerar`, `_agenda_dos_shorts`), `interface/tema.py` (`SITUACAO_SHORT`),
    `interface/dica.py` (guarda o texto da dica para os testes).
- Revisão final das telas: o cartão do projeto não deixa mais um espaço vazio em cima quando ainda não tem miniatura, e
  a coluna "Status" da aba Vídeos longos virou "Situação" (igual à aba Shorts).
- Bugs reportados pelo app: nenhuma issue `bug-do-app` aberta nesta versão.

## [1.12.0] - 2026-12-02

Versão de **recurso novo**: a aba **Reels e TikTok** posta o Short do dia no TikTok e no Instagram com um clique.

### Novidades
- **Aba "Reels e TikTok"** (barra lateral, entre Publicação e Configurações): no dia em que um Short sai no YouTube, ele aparece aqui (e um aviso aparece no canto: "🎬 Liberado para TikTok e Reels"). Um clique em **"▶ Postar … no TikTok e Reels"** e o Studio posta nas duas redes com **o mesmo título e a mesma descrição** do YouTube. Com um Short só liberado, o botão já mira nele: é só clicar.
  - Antes do horário do YouTube o Short aparece como "libera às 12:00" (não sai no TikTok antes do YouTube).
  - Os Shorts que o "Limpar a lista" escondeu na tela Publicação continuam aparecendo aqui. "Mostrar mais antigos" mostra os de mais de 7 dias.
  - Botão direito num Short: postar só no TikTok ou só no Reels, ver e mudar a legenda (só para TikTok e Reels), abrir no YouTube, assistir, ver o print do post ou do erro, "Já está lá", "Não está lá: postar de novo", não postar numa rede, esconder.
- **Robô do Studio:** um navegador (Chrome ou Edge) com um perfil **só do Studio**, onde você entra no TikTok e no Instagram **uma vez por PC** (tela **⚙ Contas**, pode ser pelo QR code do celular). Não usa o seu Chrome do dia a dia nem o Claude. O Studio nunca vê nem guarda a sua senha.
- **Nunca posta duas vezes:** o robô anota que vai clicar em Publicar antes de clicar. Erro antes disso = **⚠ erro** (nada foi publicado; ele tenta de novo sozinho mais uma vez). Erro depois = **? conferir**: o Studio pergunta (botão direito) em vez de postar de novo. Só um robô roda por vez, e o "Parar" no meio também é tratado.
- **A legenda é conferida:** antes de publicar, o robô lê a legenda de volta. Se não ficou igual ao texto do YouTube, não publica.
- **Testar sem postar** (⚙ Contas): o robô faz o caminho inteiro com um vídeo de teste e para antes de publicar.
- **Modo assistido** (⚙ Contas): o robô preenche tudo e você clica em Publicar. **Janela minimizada**: a janela do robô não aparece (bom durante a live). **Limite por dia**: 3 por rede (para não parecer spam).
- Captcha ou "confirme que é você" no caminho: o robô pede para você resolver na janela dele e espera 3 minutos. Ele nunca tenta resolver sozinho.

### Mudanças
- **Atalhos:** `Ctrl+5` agora abre **Reels e TikTok**; **Configurações passou para `Ctrl+6`**. O rodapé da barra lateral mostra "Ctrl+1..6".
- A tela Tarefa ("Abertas agora") mostra "Postar no TikTok e Reels" e "Robô: conectar conta".
- O instalador ficou ~25 MB maior (a biblioteca `patchright` do robô; ela usa o Chrome/Edge do PC, não baixa navegador).

### Bom saber
- **Primeira versão do robô.** Os botões dos sites foram montados sem um teste com as contas do canal (você escolheu testar no uso). Se algum passo falhar, o Studio para antes de publicar, guarda um print do erro em `%LOCALAPPDATA%\FamosoZora Studio\redes_sociais\erros` (só no seu PC) e avisa. Use o 🐞 Reportar bug; enquanto isso, o modo assistido ajuda.
- O robô usa os sites do TikTok e do Instagram. **Isso pode ir contra as regras deles sobre automação:** com 1 post por dia o risco é baixo, mas não é zero.
- O link na legenda não é clicável no TikTok nem no Instagram (é assim nos dois apps).
- Para desligar a aba: `"redes_sociais_ativo": false` no `config.json`. Para remover de vez: `docs/REDES SOCIAIS.md` (seção 9).
- Detalhes técnicos: pasta nova `app/redes_sociais/` (`estado.py`, `lista.py`, `legenda.py`, `navegador.py`, `seletores.py`, `tiktok.py`, `instagram.py`, `postar.py`, `conectar.py`) e `app/interface/pagina_redes_sociais.py`. Ganchos marcados `# redes sociais (1.12.0)` em `interface/janela_principal.py`, `interface/tela_tarefa.py`, `nucleo/comum.py`, `app/requirements.txt`, `build/montar_app.ps1` e `testes/test_telas.py`. Estado em `<pasta de trabalho>\configuracoes\redes_sociais.json`. Testes novos: `testes/test_1_12_0.py` e a aba no teste de telas. Guia novo: `docs/REDES SOCIAIS.md`; seções novas no `COMO USAR.md` (18 e os ajustes), `PUBLICAR.md`, `README.md` e `CLAUDE.md`.
- Diagnóstico: `docs/relatorios/DIAGNOSTICO-1.12.0.md`.

## [1.11.5] - 2026-11-29

Versão de **ajuste**: o Short tem no máximo 1 minuto e o Studio avisa de versão nova mesmo aberto o dia todo.

### Mudanças
- **Short com no máximo 1 minuto.** Antes o Claude podia escolher cortes de até 3 minutos, e o gancho e o final com INSCREVA-SE nem entravam na conta (um corte de 2:59 virava um Short de mais de 3 minutos, e aí o YouTube nem trata como Short). Agora:
  - o limite vale para o **Short pronto** (gancho + corte + final): no máximo **60 segundos**;
  - o Claude é avisado e pede cortes **bem enxutos**, de 15 a 51 segundos, começando direto na ação e terminando logo depois do ponto alto. Se mandar um corte que não cabe, o Studio recusa e pede de novo;
  - se um Short passar de 60 s (um momento muito bom que não dá para encurtar, um corte antigo ou um esticado no editor), o Studio **acelera o Short** até **1,25x** para caber. A legenda, a música e os efeitos aceleram juntos e continuam no lugar. A voz não fica fina (`atempo`). A tela da geração mostra quando acelerou ("acelerado 1.10x para caber em 60s") e avisa se nem acelerando coube;
  - para mudar: `"shorts_duracao_maxima"` (segundos; `0` = o limite do YouTube, 3 minutos) e `"shorts_velocidade_maxima"` (`1` = nunca acelera) no `config.json`.
  - Os Shorts já gerados só mudam quando forem gerados de novo. A prévia do editor de legendas mostra o Short na velocidade normal.
  - Arquivos: `shorts/duracao.py` (novo: as contas do tamanho), `shorts/pedido_cortes.py` (`texto_duracao`), `shorts/cortes_com_claude.py` (`validador` confere o Short pronto), `shorts/gerar_shorts.py` (`medir_corte` calcula a velocidade, `avisar_tamanho`), `shorts/montagem.py` (`velocidade`: `setpts` + `atempo` no fim), `nucleo/comum.py`, `docs/DIRETRIZES DO CANAL.md`. Teste novo: `testes/test_1_11_5.py`.

- **O Studio avisa de versão nova mesmo aberto o dia todo.** Antes ele só procurava atualização na hora de abrir: quem deixa o Studio aberto direto nunca ficava sabendo. Agora ele procura de novo **de hora em hora** e, quando acha:
  - mostra um aviso no canto da tela (uma vez só para cada versão, para não encher o saco);
  - deixa um botão laranja **⬆ Atualizar para X** na barra da esquerda, embaixo, até você atualizar. Clicar nele abre as novidades e o "Atualizar agora";
  - nenhuma tela abre sozinha no meio do que você está fazendo.
  - Se tiver tarefa rodando (lote, Shorts, episódio), o "Atualizar agora" pergunta antes, porque o Studio precisa fechar para instalar. Dá para esperar terminar: o botão continua lá.
  - No modo desenvolvedor, o botão é **⬇ Código novo no GitHub**. As mudanças que só existem neste PC não geram aviso de hora em hora.
  - A caixinha das Configurações agora se chama "Procurar atualizações (ao abrir e de hora em hora)" e desliga as duas procuras.
  - Arquivos: `interface/janela_principal.py` (`procurar_atualizacao_de_hora_em_hora`, botão `btn_atualizacao`, `_pode_atualizar_agora`, `fechar(perguntar=False)`), `interface/aviso_atualizacao.py` (`antes_de_atualizar`), `interface/pagina_configuracoes.py`. Teste novo em `testes/test_telas.py`.

## [1.11.4] - 2026-11-26

Versão de **correção e ajuste**: a prévia do Short mostra a legenda, a palavra falada não cresce mais, a música combina com o Short e o editor não fica mais parado em "Abrindo..." sem explicar nada.

### Mudanças
- **A prévia do Short mostra a legenda** ("Revisar legendas", com "Vertical" ligado): igual à do Short pronto, com a mesma fonte, a cor de cada pessoa, a posição, o destaque da palavra falada, a censura e o nome de quem fala (se ligado). Editou uma fala? A prévia muda na hora. Com "Vertical" desligado ela some, porque o estilo é feito para a tela em pé e sairia esticado. Arquivos: `interface/editor_legendas.py` (`_legenda_na_previa`), `editor/janela_editor.py` (`definir_legenda`) e `editor/player.py` (`legenda`).
- **Chega de música de elevador em Short engraçado.** O programa só traz duas músicas, as calminhas de espera do canal (`idle_zora`, na pasta `geral`), e as pastas por clima vêm vazias. Antes, "pasta do clima vazia" = "usa a geral", então todo Short, até o engraçado e o caótico, saía com música de espera. Agora a `geral` só entra no clima **calmo**. Nos outros climas, sem música própria, o Short sai **sem música** e o Studio avisa qual pasta precisa de músicas (`musicas\engracado`, `musicas\caotico`...). O LEIA-ME da pasta diz onde achar de graça (Biblioteca de áudio do YouTube Studio) e qual humor usar em cada clima. Quem quiser o jeito antigo: `"musica_geral_serve_para": ["todos"]` no `config.json`. Os Shorts já gerados só mudam quando forem renderizados de novo. Arquivos: `shorts/biblioteca.py` (`geral_serve_para`, `opcoes_de_musica`), `nucleo/comum.py`, `musicas/LEIA-ME.txt`.
- **A palavra falada não cresce mais** na legenda dos Shorts: ela só fica mais forte (cheia) que as outras, e a cor já mostra. Quem quiser o jeito antigo: `"legenda_palavra_maior": true` no `config.json` (`shorts/legendas.py`).

### Correções
- **Editor parado em "Abrindo..."** (relatado pelo dono: no "Revisar legendas", o vídeo ficava preto, sem a linha do tempo e sem a prévia vertical). Não deu para repetir o problema aqui: com uma live curta, com uma live de 2 horas, analisada ou não, o Short abriu completo. Por isso esta versão faz o editor **contar o que está acontecendo**:
  - se der erro ao montar a tela, a mensagem aparece **na própria tela**, no lugar do "Abrindo...", e vai para o `studio.log`. Antes, a linha do tempo e o vídeo simplesmente não apareciam;
  - se abrir demorar, a tela mostra **em que etapa está** e há quanto tempo ("medindo o som e a imagem do Short, 12 s");
  - passou de 40 s, o editor anota no `studio.log` **a linha exata do programa onde parou**. Ela vai junto no "🐞 Reportar bug", e com isso dá para achar a causa.
- Arquivo: `app/editor/janela_editor.py` (`_vigiar_abertura`, `pilha_da_linha`, `_carregou` protegido). Teste novo em `testes/test_editor_telas.py`.

## [1.11.3] - 2026-11-26

Versão de **correção**: ficou mais fácil achar os vídeos na hora de enviar para o YouTube.

### Mudanças
- **Pasta `publicar` arrumada:** agora ela fica só com duas pastas.
  - **`ENVIAR ESTES VIDEOS`**: todos os vídeos do envio juntos, para selecionar tudo (Ctrl+A) e arrastar de uma vez para o YouTube Studio. É a antiga `_para_enviar`, que sumia no meio das outras.
  - **`pacotes`**: uma pasta por vídeo, mais os pedidos. É o "recibo" de cada envio, onde o Claude grava se agendou e o link. Não precisa abrir.
  - Os pacotes antigos que estão direto em `publicar` continuam funcionando e vão para a Lixeira sozinhos 7 dias depois de o vídeo entrar no ar. Os pedidos antigos (`pedido_....txt`) vão para `pacotes` no próximo envio.
- **O Claude abre a pasta dos vídeos na hora certa:** antes, o Studio abria a pasta logo no começo e ela ficava escondida atrás das outras janelas. Agora o Claude Code abre o YouTube Studio, depois **abre a pasta `ENVIAR ESTES VIDEOS` na sua frente** e só então pede para arrastar. Ele pode abrir essa pasta sem pedir licença (só o comando que abre pastas no Explorer). No Cowork, o Studio continua abrindo a pasta sozinho.

## [1.11.2] - 2026-11-25

Versão de **correção**: a aba Vídeos longos ficou com 4 passos e a "Edição do Claude" não abre mais vazia.

### Mudanças
- **Aba Vídeos longos com 4 passos:** saiu o botão solto "Edição do Claude (título, capítulos, cortes grandes)". Ele sobrava: o **Publicar** já pede ao Claude o título, a descrição e as tags quando faltam; os capítulos vêm dos marcadores do editor; e os cortes, do Auto-Edit. A Edição do Claude continua no botão direito, para quem quiser os cortes grandes dele.
- A coluna "Edição do Claude" virou **"Edição"** e mostra quem já editou a live: `editor`, `Claude`, `editor + Claude` ou `-`. O próximo passo de uma live transcrita agora aponta para o editor, não para o Claude.

### Correções
- **"Edição do Claude" abria uma tela vazia** ("sai 0 de 0 trechos", sem título e sem capítulos) numa live já analisada pelo Auto-Edit. A análise cria o `edicao.json` só com os cortes dela, e o Studio achava que o Claude já tinha editado só porque o arquivo existia. Agora ele confere se o arquivo tem algo que o Claude escreveu (cortes, capítulos ou título); se não tiver, pede ao Claude. A coluna mostrava "ok" pelo mesmo motivo.

## [1.11.1] - 2026-11-25

Versão de **correção**: o editor **travava o app inteiro** ao abrir uma live longa (9 h) na 1.11.0.

### Correções
- **App travando ao abrir o editor numa live longa:** ao abrir, o editor calcula todas as versões da edição (Padrão, Enxuto, Melhores momentos...) para mostrar quanto cada uma dura. Três contas por dentro comparavam cada pedaço com **tudo** (cada corte com as ~80 mil palavras da live; cada trecho com todas as milhares de sugestões), e o tempo crescia ao quadrado: numa live de 9 h eram dezenas de segundos de tela congelada, e cada versão ainda relia os arquivos grandes de som, imagem e transcrição. Agora as contas olham só o que está perto (busca por bisseção e varredura em ordem), com **o mesmo resultado de antes** (conferido em milhares de casos nos testes), e as versões usam o que o editor já leu: de ~6 s por versão para ~0,2 s.
- A linha do tempo "👁 Como ficou" ficou bem mais leve pelo mesmo motivo (a conversão de tempo do vídeo final usa bisseção).

## [1.11.0] - 2026-11-25

Versão de **recurso novo**: o editor agora tem **versões da edição** (Padrão, Enxuto, Bem enxuto, **Melhores momentos** e Resumão), cada uma com a duração que vai ficar, e mostra **como o vídeo ficou** depois de aceitar os cortes, com o botão **Cortar mais** para tirar ainda mais.

### Novidades
- **Versões da edição: Padrão, Enxuto, Bem enxuto, Melhores momentos e Resumão:** no editor, a lista **Versão da edição** mostra quanto cada versão dura (ex.: "Padrão (TV) · 8 h 09 min", "Melhores momentos · 43 min") e troca na hora; os cortes que você marcou à mão ficam e o Ctrl+Z desfaz. A versão com que o editor abre se escolhe em **Configurações → Cortes automáticos** (`autoedit_versao_padrao`).
- **Melhores momentos pelo Claude:** a análise ganhou a etapa 7: o Claude lê a live inteira e marca os melhores momentos (risada, jogada, susto, virada...), cada um com o contexto e uma nota de 1 a 10. O Studio escolhe pelas notas quantos cabem (~8% da live, entre 10 e 45 min; o Resumão, ~15 min), e dentro de cada momento ainda tira os silêncios mortos. Live analisada antes: ao escolher essa versão, o Studio pergunta se pode pedir ao Claude agora. Sem o Claude Code, escolhe pelos trechos com mais conversa.
- **Editor: "👁 Como ficou":** quando você aceita as sugestões, a linha do tempo já mostra o vídeo **cortado** (as partes que saem somem e a régua mostra o tempo do vídeo final) e o vídeo toca pulando os cortes, para você conferir. Dá para ligar e desligar a qualquer momento (caixinha ao lado do "Ver tudo").
- **Editor: "✂ Cortar mais":** ainda ficou longo? Cada clique faz uma **rodada nova** de sugestões, com regras mais rígidas (tempos mínimos menores e, a partir da 2ª, silêncio também durante o jogo), **só no que ficou**. Você revisa e aceita como as outras; a lista mostra de que rodada cada sugestão veio.

## [1.10.0] - 2026-11-25

Versão de **recurso novo**: a live **já chega ao editor analisada** (com as sugestões de corte), o episódio **continua de onde parou** se o Studio fechar no meio, e foi corrigido o defeito que fazia o **episódio sair do tamanho da live, sem nenhum corte**.

### Novidades
- **A live já chega ao editor analisada, com as sugestões de corte:** o "Transcrever a live" da aba Vídeos longos (e soltar um vídeo nessa aba) agora transcreve **e já analisa** a live em seguida, na mesma tarefa. E se você abrir o editor numa live ainda sem análise, ela começa sozinha (com aviso, sem perguntar "Começar?"). Se a análise já estiver rodando, o editor só acompanha (não começa outra) e mostra as sugestões quando terminar.
- **Andamento da análise de verdade:** além de "Etapa 1 de 7", o editor mostra a % da etapa, quanto falta nela e a % geral (antes a barra mal se mexia numa live longa e parecia travada).
- **Fechar o editor não cancela mais a análise:** ela continua em segundo plano; abrindo o editor de novo, ele acompanha. Para parar, use o botão "Cancelar".
- **"▶ Assistir o episódio":** depois de gerar, o botão aparece na própria tela da tarefa, na revisão do vídeo longo e na aba Vídeos longos (linha de botões e botão direito). Antes só tinha "Abrir a pasta".
- **Título e descrição do episódio pelo Claude:** quando o episódio foi feito só no editor (sem a "Edição do Claude"), a tela de publicar vinha só com o nome do vídeo. Agora, ao clicar em Publicar, o Claude do PC escreve o título, a descrição e as tags a partir da transcrição (você revisa antes de confirmar). Se o Claude falhar, a tela abre do mesmo jeito.
- **Gerar o episódio continua de onde parou, mesmo numa live sem cortes:** antes, o Studio só guardava trechos inteiros, e uma live sem nenhum corte era um trecho só de horas ("[0/1]"): fechar o app no meio = começar do zero. Agora os trechos longos são montados em **pedaços de até 5 minutos**, e cada pedaço pronto fica guardado. As emendas entre os pedaços não aparecem (sem fade na imagem nem no som). Bônus: com pedaços, a placa de vídeo monta 2 ao mesmo tempo, então até a live sem cortes fica mais rápida. Ajuste no `config.json`: `episodio_pedaco_max_s`.
- **Fechar o Studio com uma tarefa rodando:** ele pergunta antes e para a tarefa direito, junto com o ffmpeg (antes, o ffmpeg podia ficar rodando escondido e segurando o arquivo).
- **Ao abrir o Studio com um episódio pela metade:** ele pergunta se quer continuar de onde parou. "Não" não pergunta de novo para aquela vez; o botão "Gerar" continua de onde parou do mesmo jeito.

### Correções
- **Episódio saindo do tamanho da live (9 h → 9 h), sem nenhum corte:** o editor de vídeo gravava a marca "predefinição do Auto-Edit" no `edicao.json` toda vez que salvava, mesmo sem a live ter sido analisada. Com essa marca, o gerador desligava o corte automático das pausas sem fala ("o Auto-Edit cuida disso"), mas o Auto-Edit não tinha corte nenhum. Agora o modo Auto-Edit só vale com trechos de verdade (da análise ou marcados à mão); sem eles, as pausas sem fala voltam a sair. O editor também deixou de achar que a live "já foi analisada" por causa dessa marca (o aviso "ainda não foi analisada" sumia e o botão virava "Analisar de novo").
- **Trava antes de gerar à toa:** se quase nada vai ser cortado (menos de 1% da live), o gerador avisa e pergunta antes de gastar horas. O "Gerar o episódio" do editor também pergunta quando a live não foi analisada.
- **"Abertas agora" e o mouse piscando sem parar enquanto gera o episódio:** a cada linha de andamento (várias por segundo), o Studio apagava e criava de novo todos os botões da lista "Abertas agora" só para trocar a % no título. Agora ele só troca o texto do botão que já existe, e nem isso quando o título é o mesmo. Vale para qualquer tarefa (transcrever, gerar Shorts, gerar o episódio...).

### Ajustes
- **Sem o aviso de duração do outro** ("precisa ter de 5 a 20 s"): um outro mais longo funciona normalmente com a tela final do YouTube. O Studio só avisa se não conseguir abrir o vídeo do outro.
- Barra lateral: **Vídeos longos** agora vem antes de **Shorts** (os atalhos mudam junto: `Ctrl+2` = Vídeos longos, `Ctrl+3` = Shorts).
- **Barra de cima escura:** a faixa do Windows no topo do Studio (com o título e os botões minimizar/maximizar/fechar) não é mais branca: fica na cor do Studio no Windows 11 e escura no Windows 10. Os botões e o encaixar nas laterais da tela continuam funcionando como antes.
- **Juntar → Transcrever sem procurar o vídeo:** quando o "Juntar vídeos" termina, ele anota onde salvou o vídeo novo. O "Transcrever a live" abre a janela de escolher **direto nessa pasta, com o nome do vídeo já escrito** (é só clicar em Abrir). Depois que esse vídeo é transcrito, volta a abrir na pasta de vídeos de sempre.

## [1.9.2] - 2026-11-22

Versão de **correção e ajuste**: o vídeo do editor volta a tocar e **tudo abre dentro da janela do Studio**, sem janelas soltas.

### Tudo dentro do Studio (sem abrir outra janela)
- **Antes:** Revisar legendas, o editor do vídeo longo, Publicar, Excluir, Reportar bug, Pessoas e cores, o lote etc. abriam cada um numa janela separada do Windows.
- **Agora:** abrem **no lugar das páginas**, dentro da própria janela do Studio. Em cima aparece **"← Voltar"**, que faz o mesmo que fechar a janela antes (pergunta se quer salvar etc.).
- Na barra da esquerda aparece **"Abertas agora"**: clicar numa página (Shorts, Publicação...) não fecha o que estava aberto. Dá para voltar clicando nela ali, ou fechar no **✕**. Ao sair da tela do editor, o vídeo pausa sozinho.
- **Sem janela preta:** Transcrever, Gerar Shorts, Renderizar um Short, Gerar o episódio e Ativar a placa de vídeo rodam escondidos. O andamento fica numa tela **Tarefa**, dentro do Studio: o texto do programa, a barra com a %, e a % também aparece em "Abertas agora". Se o programa fizer uma pergunta, a tela vem para a frente com uma caixa para responder. No fim aparece o aviso de pronto (ou de erro) no canto.
- **Marcar câmera e gameplay** também abre dentro do Studio (antes era um programa à parte).
- Continuam como janelinhas do Windows só as perguntas rápidas (Sim/Não, avisos) e a escolha de arquivo/pasta.
- Arquivos: `app/interface/telas.py` (novo: as telas internas e a navegação), `app/interface/tela_tarefa.py` (novo: a tela Tarefa), `utilidades.rodar_script` (roda escondido com o Studio aberto), `interface/marcar_camera.py` (`abrir_no_studio`) e todas as telas que usavam `tk.Toplevel` (agora `nova_janela`).

### Publicação: botão "🧹 Limpar a lista"
- Tira da lista de uma vez os vídeos **agendados, no ar e com erro**. Os que ainda estão **na fila** ou **com o Claude** continuam aparecendo, porque ainda estão andando.
- **Não apaga nada e não cancela nada no YouTube**, só esconde: os dias já ocupados continuam contando para o próximo dia livre dos Shorts (senão um Short novo poderia cair num dia que já tem Short), o mesmo vídeo continua sem poder ser publicado duas vezes e os pacotes antigos continuam sendo limpos sozinhos.
- **"Mostrar os escondidos (N)"** traz tudo de volta.
- Arquivos: `app/publicacao/fila.py` (`limpar_concluidos`, `mostrar_escondidos`) e `app/interface/pagina_publicacao.py`.

### Correções
- **O vídeo do editor não tocava (tela preta, relógio parado em 00:00:00)** e, por isso, clicar na timeline também não levava o vídeo a lugar nenhum. A causa: o app baixa sempre o mpv mais novo, e a partir do mpv 0.38 o comando que abre o vídeo mudou de formato (o ponto de partida virou outra coisa), então o vídeo nunca chegava a abrir. Agora o ponto de partida é passado de um jeito que funciona em qualquer versão do mpv (`app/editor/player.py`).
- O mesmo defeito deixava o **editor do vídeo longo** parado em "Abrindo...", com a tela preta e sem as sugestões: também resolvido.
- Os erros do próprio mpv (vídeo que não abre, filtro errado) agora vão para o `studio.log`, para dar para descobrir o que houve se o player falhar de novo.

### Removido
- **"Outro editor"** (exportar o episódio para Premiere/DaVinci em XML ou um arquivo por trecho para o CapCut): saiu do editor e do botão direito da live, a pedido do dono. Arquivo `app/videos_longos/exportar_outro_editor.py` apagado, com os testes e a seção no `docs/COMO USAR.md`.

## [1.9.1] - 2026-11-21

Versão de **ajuste**: a revisão dos Shorts virou uma **tela de edição estilo CapCut**, que já abre com tudo montado, e o editor do vídeo longo segue o mesmo jeito. Letras menores e mais fácil de entender.

### Editor mais limpo e mais fácil de entender (Short e vídeo longo)
- **Letras e botões menores** no editor e na tela do Short (sobra mais espaço para o vídeo e a timeline). Estilos novos `Editor.TButton`, `EditorPasso.TButton` e `Editor.Treeview` em `interface/tema.py`.
- **Nomes claros:** "▶ Tocar" / "⏸ Pausar", "Velocidade", "Assistir: Original · Prévia do resultado · Só o que vai sair", "✨ Analisar a live", "✨ Sugerir cortes", "✔ Aceitar", "✖ Recusar", "🎬 Gerar o episódio", "🎬 Renderizar", "📅 Publicar".
- **Dica ao passar o mouse** em cada botão, dizendo o que ele faz e o atalho (`interface/dica.py`, novo).
- **Legenda das cores** logo em cima da timeline (silêncio, sem jogo, sem ação, dúvida, corte seu, fica, sai, acelera) e a lembrança "clique para pular · arraste as bordas · botão direito: mais opções".
- **Editor do vídeo longo no mesmo jeito:** abre ocupando a tela toda (Windows), com a **lista das lives à esquerda** (clique noutra live para trocar sem sair do editor; ● = já analisada), o vídeo no meio, as sugestões à direita e a timeline embaixo.

### "Revisar legendas" agora é uma tela de edição, estilo CapCut
- **Antes:** a revisão era só uma lista de falas. Para ver o vídeo era preciso clicar em "✂ Ajustar corte", que abria outra janela.
- **Agora:** é uma tela só, que já abre com tudo pronto (no Windows, ocupando a tela inteira):
  - **à esquerda**, a lista de Shorts do projeto. Clicar num Short já carrega tudo dele;
  - **no meio**, o **vídeo do Short** (prévia vertical: câmera em cima, jogo embaixo), com tocar/pausar, velocidade (1x, 1,5x, 2x, 4x, com a voz normal) e **Prévia** (toca já sem os pedaços cortados);
  - **à direita**, as abas **Legenda** (as falas e a caixa para editar), **Falantes** e **Áudio e edição**, e os botões **Salvar**, **Renderizar** e **Publicar**, sempre à vista;
  - **embaixo, na largura toda, a timeline** com as faixas:
    - **vídeo**: miniaturas, onda do som, sugestões de corte e o que fica e o que sai;
    - **LEGENDA**: cada fala é um bloco (a selecionada em laranja, a que está tocando em azul); clicar num bloco seleciona a fala;
    - **MÚSICA**: a música do Short, as trocas de música e os efeitos sonoros (♪).
- **Clicar numa fala** (na lista ou na faixa LEGENDA) leva o vídeo até ela. **Espaço** na lista toca o vídeo a partir da fala selecionada (antes tocava só o áudio). A fala da vez fica destacada enquanto toca.
- Na timeline dá para arrastar o começo e o fim do Short, cortar com I, O e X (com o foco na timeline) e aceitar ou recusar as sugestões de corte (◀ ▶ ✔ ✖ Todas, na linha de cima da timeline). Tudo é salvo sozinho, e o **Renderizar** já gera o Short com os cortes e a legenda acompanhando.
- O botão "✂ Ajustar corte" saiu (o editor agora está na própria tela).
- Cabe numa tela de 1366x768: a lista de Shorts e as faixas da timeline ficam mais finas em telas pequenas.
- Sem o player (`libmpv-2.dll`), o meio mostra a miniatura do ponto atual, e o Espaço volta a tocar só o áudio da fala.
- Arquivos: `app/interface/editor_legendas.py` (a tela), `app/editor/janela_editor.py` (o editor ganhou uma versão "encaixada", para ficar dentro de outra janela) e `app/editor/timeline.py` (faixas extras LEGENDA e MÚSICA; faixas mais finas em tela pequena).

## [1.9.0] - 2026-11-21

Versão do **Auto-Edit**: o Studio analisa a live bruta e sugere sozinho onde cortar (silêncio, sem jogo, sem ação, papo fora do jogo), e você revisa num editor de vídeo dentro do próprio Studio.

### Bugs reportados pelo app (issues #7 e #8)
- **Problema:** "os vídeos não estão seguindo o padrão do canal" e "a descrição também não pega a do canal". O Studio não tinha onde guardar o texto padrão das descrições do canal: cada episódio saía só com o que o Claude escrevia.
- **Agora:** **Configurações → Legenda e Shorts → "Descrição padrão do canal (vídeo longo)"** abre o `descricao_padrao.txt`. O que você escrever lá (links, redes, hashtags; `{canal}` vira o link do canal) **vai sozinho no fim da descrição de todo vídeo longo**, depois dos capítulos. O Claude também recebe esse texto no pedido da edição, para escrever no mesmo estilo (sem repetir). Arquivos: `nucleo/comum.py`, `publicacao/rascunhos.py`, `videos_longos/pedido_edicao.py`, `interface/pagina_configuracoes.py`, `padrao/descricao_padrao.txt`.
- Se o "padrão do canal" que você quis dizer também é do **título** (por exemplo "Série - Ep. 3: ..."), me conte como é o formato que eu coloco nas regras.

### Instalador e testes
- O instalador leva as pastas novas (`autoedit`, `editor`), a biblioteca `python-mpv` e o **`libmpv-2.dll`** (o player), baixado da compilação de shinchiro do mpv. Se esse download falhar, o instalador sai mesmo assim e o editor abre só com as miniaturas. O modo desenvolvedor (`preparar_dev.ps1`) também baixa o `libmpv-2.dll` (precisa do 7-Zip).
- Testes novos: `testes/test_1_9_0.py` (regras, consistência, trechos, mapa de tempo, desfazer, migração, capítulos, introdução protegida, continuar de onde parou, XML, descrição padrão; e, com o ffmpeg, um vídeo de amostra com fala, silêncio, tela parada, tela preta, "menu" e jogo), `testes/test_editor_telas.py` (o editor tecla a tecla) e `testes/test_ponta_a_ponta_1_9_0.py` (episódio com corte e trecho acelerado, Short com corte por dentro, exportar). Vídeo de amostra: `testes/amostra_autoedit.py`. O Claude é sempre "de mentira" nos testes.
- Diagnóstico e resultados: `docs/relatorios/DIAGNOSTICO-1.9.0.md` e `docs/relatorios/TESTES-1.9.0.md`. Guia: seções novas no `COMO USAR.md` (editar vídeo longo, ajustar corte do Short, atalhos, predefinições, exportar para outro editor).

### Auto-Edit: o motor de análise (novo)
- Pasta nova `app/autoedit/`. "Analisar a live" faz, uma vez só por live (fica guardado em `<projeto>\analise\`):
  1. **Versão leve** para o editor (`proxy.mp4`, 540p, quadro-chave a cada 0,5 s; NVENC com placa NVIDIA, x264 sem placa);
  2. **Som**: volume do jogo a cada 0,1 s e a onda para a timeline. A fala vem dos tempos das palavras da transcrição, reforçada pelo detector de voz que já vem no faster-whisper;
  3. **Imagem**: movimento só na **área do jogo** (a câmera fica de fora, porque ela sempre mexe), tela congelada, tela preta e trocas de cena;
  4. **Miniaturas** da timeline (uma a cada 5 s);
  5. **O Claude olha a tela**: mosaicos de 16 miniaturas; ele diz o que é menu, loading, espera, área de trabalho, cutscene ou jogo. Só vão os trechos em que o som e a imagem não têm certeza;
  6. **O Claude lê a conversa**: marca o papo fora do jogo (só como sugestão amarela) e acha a **introdução do episódio**;
  7. **Decide os cortes** com as regras da predefinição. É sempre a mesma conta: o mesmo vídeo com a mesma predefinição dá o mesmo resultado.
- Sem o Claude Code no PC, a análise roda sem as etapas 5 e 6 e avisa.
- Um projeto pode ter a sua própria área da câmera (`camera_area`/`gameplay_area` no `projeto.json`); sem ela, vale a do canal.

### Predefinições de corte (novo)
- Duas de fábrica, em `app/padrao/predefinicoes_corte.json`: **Longo (TV)** (corta só tempo morto de verdade e mantém as pausas naturais do jogo, como pedem as diretrizes) e **Short (dinâmico)** (cortes mais justos). Cada regra tem margem antes/depois, mínimo de cada tipo, juntar cortes próximos, nunca cortar no meio da palavra, ímã nas trocas de cena e fade de áudio em todo corte.
- Opção "acelerar em vez de cortar" (desligada por padrão): o trecho sem ação passa em 2x em vez de sair.

### Editor de vídeo dentro do Studio (novo)
- Pasta nova `app/editor/`. Na aba **Vídeos longos**, o botão principal agora é **"Editar"**: abre o editor com a live inteira.
  - **Em cima, o player** (mpv dentro da janela), de **0,5x a 4x**, com a voz normal (sem voz de esquilo). Embaixo dele: tempo atual, duração original e **duração final** (muda na hora).
  - **Embaixo, a timeline**: miniaturas, onda de som, **sugestões coloridas** (vermelho = silêncio, cinza = sem jogo, roxo = sem ação, amarelo = dúvida/papo fora, laranja = corte seu), **resultado** (verde fica, riscado sai, azul acelera) e marcadores (⭐ Short, 📑 capítulo, 📝 nota). Ctrl + roda do mouse dá zoom; arrastar a borda de um trecho ajusta (com ímã nas palavras e trocas de cena; com Alt, sem ímã).
  - **Do lado, a lista das sugestões** com filtro por motivo, "Aceitar todas deste tipo" e clique para ir até ela.
  - **Três jeitos de assistir:** "Original", **"Prévia do resultado"** (pula sozinha o que sai; é assim que dá para ver a live em 4x) e "Só o que vai sair" (para conferir rápido que nada bom foi embora).
  - **Atalhos de editor profissional:** J/K/L, Espaço, I/O/X, C, Delete, R, N/B, Enter/Backspace, setas (quadro, 5 s, troca de cena), M, Ctrl+Z / Ctrl+Shift+Z sem limite e **?** para ver todos. Dica discreta nas primeiras vezes.
  - **Botão direito num trecho:** Manter, Cortar, Acelerar 2x, Ouvir só este trecho, Mandar para Shorts, Virar capítulo, Nota, marcar a introdução.
  - **Relatório** ao lado da predefinição ("Saem 41 min: 18 de silêncio, 15 de sem jogo...") e, se você recusar muitas sugestões de um tipo, a sugestão de afrouxar a regra (você decide).
  - **"Analisar de novo com esta predefinição"**: refaz as sugestões na hora, sem perder os seus cortes.
  - **Salva sozinho** (no máximo 1 s depois de cada mudança) no `edicao.json`; na primeira gravação, a versão de antes vira `edicao.anterior.json`.
  - **Sem o player** (falta o `libmpv-2.dll`), o editor abre do mesmo jeito, mostrando a miniatura do ponto atual, e avisa.
  - Cabe numa tela de 1366x768. Um botão apertado enquanto o vídeo ainda está abrindo só avisa "espere".
- **Vídeo longo:**
  - **Introdução do episódio**: o Claude acha e ela aparece destacada no começo. É protegida: cortar dentro dela pede confirmação. Para episódio de série sem introdução, o editor avisa.
  - **Capítulos**: um marcador 📑 vira capítulo do `edicao.json`, e os tempos são recalculados para o vídeo final.
  - **"Mandar para Shorts"** (⭐): cria o corte no `cortes.json` do projeto, com começo e fim sugeridos (encaixados nas pausas da fala), e ele aparece no estúdio de Shorts.
  - **"Gerar o episódio"** sai do editor já com o outro padrão (avisa se o outro não estiver escolhido).
  - **Vários de uma vez:** selecione várias lives → **"Analisar as N lives (Auto-Edit)"** (com ou sem o Claude). Elas são analisadas uma depois da outra, e a revisão continua sendo uma por uma.
- **Shorts: botão "✂ Ajustar corte"** no editor de Shorts. Abre o mesmo editor no modo Short, só com a janela do Short (10 s antes e depois), a **prévia vertical** (câmera em cima, jogo embaixo, igual ao render) e a predefinição **Short (dinâmico)**. Dá para arrastar o começo e o fim e cortar respiros e silêncios dentro do Short. O botão **"Renderizar este Short"** fica no próprio editor.
  - **As legendas acompanham os cortes:** a conta "tempo original → tempo final" (`autoedit/trechos.py`, `MapaTempo`) vale para todas as legendas e para a cor por falante. As palavras de dentro de um pedaço cortado somem da legenda.
  - O render (`shorts/montagem.py`) corta cada pedaço com tempo exato e junta, com um fade curtinho no áudio de cada emenda. O que foi feito fica em `edicao_shorts\NN_autoedit.json`; se o corte mudar depois (Claude de novo), essa edição deixa de valer.
- **Configurações → "Cortes automáticos"**: as regras das duas predefinições, com "Salvar" (a versão da predefinição sobe) e **"Voltar ao padrão"**.

### Exportar para outro editor (novo)
- No editor ("Outro editor ▾") e no botão direito da live: **XML** para Premiere / DaVinci Resolve (FCP7 XML, já com os cortes, apontando para o vídeo original) e **um arquivo por trecho** (para arrastar no CapCut na ordem). Fica em `episodio\outro_editor\` (`videos_longos/exportar_outro_editor.py`).
- **Não** gera projeto do CapCut: o formato dele muda e às vezes vem criptografado.

### edicao.json versão 3
- O arquivo de edição do vídeo longo ganhou os campos do Auto-Edit e do editor: `tipo`, `video_original`, `predefinicao`, `introducao`, `serie`, `trechos`, `marcadores`, `historico_versao_app`. A parte do Claude (`remover`, `manter`, `capitulos`, título...) continua igual.
- **Os arquivos antigos são convertidos sozinhos**, com cópia de segurança (`edicao.bak.json`, ou `edicao.v2.bak.json` se a anterior já existir).
- Pedir a edição de novo ao Claude **não apaga** os seus trechos, marcadores e a introdução.

### Episódio: cortes do Auto-Edit, trechos acelerados e continuar de onde parou
- O episódio passa a usar os trechos do Auto-Edit e do editor. Quando a live foi analisada, o corte de pausas da 1.8.0 fica desligado (o Auto-Edit faz esse trabalho, com as regras da predefinição), para não cortar duas vezes.
- A introdução do episódio e os momentos que o Claude marcou em `manter` ficam protegidos das sugestões automáticas.
- Corte pequeno do Auto-Edit é **seco** (sem escurecer), com o fade de áudio da predefinição; corte grande (mais de 30 s) ganha o fade curto.
- Trecho acelerado: imagem e som mais rápidos, com a voz normal (sem voz de esquilo).
- Os capítulos são recalculados com os cortes e as acelerações (o tempo bate com o vídeo final).
- **Se o app fechar no meio da geração do episódio**, na próxima vez ele continua de onde parou (os trechos prontos não são refeitos), desde que a edição não tenha mudado.
- Arquivos: `videos_longos/pedido_edicao.py`, `videos_longos/editar_episodio.py`, `videos_longos/edicao_com_claude.py`, `nucleo/claude_local.py` (o Claude pode ler as imagens de uma pasta).

## [1.8.0] - 2026-11-21

Versão com **vídeo longo "cortadinho"**: o Studio corta sozinho as pausas em que você fica calado. E a tela Publicação agora deixa escolher vários vídeos de uma vez.

### Vídeo longo: cortes automáticos nas pausas (novo)
- **Problema:** o episódio editado só tirava os trechos grandes que o Claude marcava (30 s ou mais). As pausas em que você ficava calado continuavam todas, e o vídeo ficava arrastado.
- **Agora**, como nos vídeos de gameplay editados (jump cuts): o Studio acha sozinho as pausas sem fala maiores que **4 s** e corta, deixando:
  - **3 s antes** de você voltar a falar (o contexto do que vai acontecer);
  - **1 s depois** de você parar de falar (a reação respira);
  - os **momentos de ação** do jogo: o Studio mede o som do jogo (uma vez, guardado em `atividade.json`) e não corta os picos (explosão, briga, morte...);
  - os momentos que o **Claude** marcar em `manter`: o pedido agora explica que as pausas são cortadas sozinhas e pede para ele marcar o que é importante mesmo sem fala (cutscene, chefe, momento tenso).
- A emenda de uma pausa é um **corte seco** (sem escurecer a tela), com um fade bem curto só no áudio, para não estalar. Os trechos grandes do Claude continuam com a transição suave.
- Na revisão do vídeo longo aparece quantas pausas saem e quanto tempo isso tira, e uma caixinha para **desligar** o corte das pausas só naquele vídeo.
- Dá para ajustar no `config.json`: `episodio_cortar_pausas`, `episodio_pausa_minima`, `episodio_contexto_antes`, `episodio_contexto_depois` e `episodio_acao_sensibilidade` (guia, seção 11).
- Arquivo novo: `app/videos_longos/pausas.py`. Mudaram `pedido_edicao.py` (plano e pedido ao Claude), `editar_episodio.py` e `interface/janela_edicao.py`.

### Publicação: escolher vários vídeos de uma vez (issue #4)
- **Problema (relatado pelo "Reportar bug"):** na tela Publicação só dava para selecionar um vídeo por vez.
- **Agora:** Ctrl + clique, Shift + clique e **Ctrl + A** escolhem vários. O botão direito com vários selecionados manda todos de novo para o Claude, marca todos como publicados ou tira todos da fila (`app/interface/pagina_publicacao.py`).
- A outra parte do relato, o limite de 10 MB do envio, já foi resolvida na 1.7.2: você arrasta os vídeos e o Claude agenda.

## [1.7.2] - 2026-11-19

Versão de **correção**: publicar Shorts grandes (você envia, o Claude confere e agenda).

### Shorts com erro "a ferramenta de upload aceita no máximo ~10 MB"
- **Problema:** o Claude in Chrome só consegue enviar arquivos de até uns 10 MB. A maioria dos Shorts é maior, então dava erro (só os pequenos eram agendados).
- **Agora:** o envio do arquivo fica com você, e o resto com o Claude:
  1. Ao publicar, o Studio junta todos os vídeos numa pasta só (`publicar\_para_enviar`, sem gastar espaço: é ligação do mesmo arquivo) e abre ela junto com o Claude Code.
  2. Quando o Claude pedir, selecione todos (Ctrl+A), arraste para o YouTube Studio (Criar > Enviar vídeos) e responda **"pronto"** na janela do Claude.
  3. O Claude acha cada rascunho pelo nome do arquivo e, um por um, confere, preenche título, descrição, tags e playlist e agenda. Nomes repetidos ganham "(2)" para ele não confundir.
- (`app/publicacao/pacote.py`, `app/publicacao/claude_pc.py`)
- **Para os vídeos com erro ou parados "com o Claude...":** na tela Publicação, botão direito em qualquer vídeo → **"Mandar de novo todos os com erro ou parados"**. Vão todos juntos, numa pasta só (`app/interface/pagina_publicacao.py`).

## [1.7.1] - 2026-11-19

Versão de **correção**: publicar pelo Claude Code voltou a funcionar.

### A janela do Claude Code abria e não fazia nada
- **Problema:** ao publicar, a janela do Claude Code abria parada, com o aviso "was read as a value of --add-dir, not as a prompt", e nada era agendado.
- **Causa:** o Claude Code mudou: agora tudo o que vem depois de `--add-dir` é lido como mais pastas. O Studio mandava o pedido ("Leia o arquivo pedido_....txt...") depois dessa opção, então o pedido virava um "nome de pasta".
- **Conserto** (`app/publicacao/claude_pc.py`): o pedido agora vai logo depois do `claude`, antes de qualquer opção. O `--add-dir` (que libera a pasta `publicar` para o Claude ler o vídeo e gravar o `resultado.json`) ficou no fim do comando, onde não engole mais nada.
- **Pergunta de permissão da pasta `publicar`:** pode responder **Sim**. Na primeira vez numa pasta nova, o Claude Code pergunta se pode confiar nela. Enquanto ele espera a resposta, a aba do Chrome pode fechar sozinha; depois do Sim, ele lembra.
- **Para os vídeos que ficaram "com o Claude...":** na tela Publicação, clique com o botão direito no vídeo e escolha **"Mandar para o Claude de novo"**.

## [1.7.0] - 2026-11-18

Versão **bonita**: revisão geral do programa inteiro (bugs, velocidade e organização), **"Reportar bug" dentro do app** e várias correções: excluir na primeira tentativa, a tecla Delete funcionando, publicar vários vídeos de uma vez e nenhuma janela repetida.

### Revisão geral: bugs corrigidos
- **Legenda editada indo para o corte errado (importante):** a legenda que você editava no editor ficava guardada pelo NÚMERO do Short (`legendas\01_editada.json`), sem dizer de qual trecho do vídeo ela era. Se você pedisse cortes novos ao Claude e gerasse de novo, o Short 01 novo (outro trecho) saía com a legenda editada do Short 01 antigo: texto e tempos de outro momento. Agora a legenda editada guarda o trecho e só vale nele; a de outro trecho vai para `legendas\antigas` (nada se perde). O mesmo vale para "qual voz é qual pessoa" (`falantes.json`). (`app/shorts/revisao.py`, `app/shorts/pessoas.py`, `app/shorts/gerar_shorts.py`, editor)
- **O mesmo Short podia ser agendado duas vezes:** a revisão antes de publicar podia ser aberta mais de uma vez; confirmando nas duas, o vídeo ia duas vezes para o YouTube. Agora só abre uma revisão por vez (clicar de novo traz a aberta para a frente) e, ao confirmar, o Studio confere de novo se o vídeo já está na fila.
- **Janelas repetidas:** além do editor de legendas, também abriam várias vezes a revisão do vídeo longo, a janela do Claude (gerar cortes / editar vídeo longo: pedia duas vezes ao Claude) e a janela Excluir. Agora cada uma abre uma vez só.
- **Tela travada ("Não respondendo"):** o "Ouvir trecho" do editor de legendas e o "Mandar para o Claude de novo" da tela Publicação faziam o trabalho pesado (cortar o vídeo, copiar o vídeo para o pacote) na mesma linha da tela, que travava. Agora rodam em segundo plano.
- **Janela preta piscando:** ao medir um vídeo pela tela (e na ferramenta de marcar a câmera), cada consulta ao ffmpeg abria uma janelinha preta por um instante. Agora roda escondido.
- **A lista de vídeos voltava para o topo** sozinha a cada atualização (e, com um lote rodando, a cada poucos segundos). Agora ela fica onde você estava.
- **Miniaturas:** num PC novo, o Studio abria um ffmpeg para CADA projeto sem miniatura, todos ao mesmo tempo. Agora faz no máximo 2 de cada vez.
- **Corte com tempo errado** (fim antes do início) não entra mais na lista de Shorts para publicar.
- **Ajustes perdidos:** o `ajustes.json` (pasta de trabalho, última tela...) era gravado direto; se o PC desligasse no meio, podia ficar pela metade. Agora é gravado de forma segura, como os outros arquivos.
- **Transcrever vários vídeos de uma vez:** um erro num vídeo parava todos os outros. Agora ele segue para o próximo e, no fim, diz quais deram erro.

### Pacotes de publicação não acumulam mais
- **Problema:** cada vídeo agendado ganha um pacote na pasta `publicar` (vídeo, thumb e dados para o Claude), e nenhum era apagado. O vídeo do pacote é uma "ligação" do mesmo arquivo do Short: por isso **excluir o projeto não liberava o espaço** enquanto o pacote existisse. E se a pasta de trabalho estiver em outro disco, cada pacote era uma cópia inteira do vídeo.
- **Agora:** uma semana depois de o vídeo entrar no ar, o pacote vai **sozinho para a Lixeira** (o Studio confere ao abrir e avisa no canto). Ajuste `publicar_limpar_pacotes_dias` (`0` = nunca). O **Excluir** também leva os pacotes dos vídeos daquele projeto que já estão no ar (os que ainda vão sair ficam, com o aviso de sempre), e a conta de "quanto vai liberar" agora não conta duas vezes o mesmo vídeo. Só mexe em pastas de dentro de `publicar`. (`app/publicacao/pacote.py`, `app/interface/janela_excluir.py`, `app/interface/janela_principal.py`, `app/nucleo/limpeza.py`)

### Revisão geral: mais rápido (trabalho em paralelo)
- **Episódio (vídeo longo):** os trechos eram montados um de cada vez. Agora são montados **2 ao mesmo tempo** (cada trecho é independente, e um ffmpeg sozinho não usa o PC inteiro). Ajuste `episodio_partes_simultaneas` (`1` = como antes).
- **Live longa com o Claude:** quando a transcrição é dividida em partes, as partes iam ao Claude uma depois da outra. Agora vão **2 ao mesmo tempo** (gerar cortes e editar vídeo longo). Se uma parte der erro, as outras param. Ajuste `claude_pedidos_simultaneos`.
- **Shorts:** enquanto o ffmpeg monta um Short, a legenda do próximo (Whisper e detector de vozes) já vai sendo preparada. Continua um ffmpeg por vez. Ajuste `shorts_preparar_enquanto_renderiza` (`false` = como antes).
- **Transcrever vários vídeos:** o Whisper é carregado uma vez só (antes era carregado de novo a cada vídeo).
- **Lista de projetos:** o `config.json` era lido de novo para cada projeto, a cada 4 segundos. Agora é lido uma vez por atualização.

### Revisão geral: organização
- **Testes antes de lançar:** o GitHub agora roda os testes automáticos (e o conferidor de código) numa máquina separada ANTES de montar o instalador. Se algum falhar, a versão não sai, e você não recebe um instalador quebrado. Num pull request para a `main`, ele também roda os testes, para ver se está tudo certo antes de juntar. (`.github/workflows/build.yml`)
- Os relatórios antigos (`DIAGNOSTICO-*.md` e `TESTES-*.md`) foram para `docs/relatorios/`. Em `docs/` ficam só os guias.
- Saiu o `build/github-actions-build.yml`, que era uma cópia idêntica do `.github/workflows/build.yml`.
- O `CLAUDE.md` ganhou o mapa completo do projeto (para o Claude saber como tudo funciona em qualquer conversa nova).
- Os ajustes novos estão no guia (`docs/COMO USAR.md`, seção 11) e no README.

### Reportar bug pelo app (novo)
- **Botão direito em qualquer lugar do Studio** (em qualquer tela e em qualquer janela, como o editor de legendas e a revisão de publicação) tem agora **"🐞 Reportar bug..."** no fim do menu. Também tem o atalho **"🐞 Reportar bug"** embaixo, na barra da esquerda.
- Abre uma janelinha para você contar o que aconteceu (a primeira linha vira o título).
- O Studio **junta o contexto sozinho**: versão, Windows, tela aberta, vídeos selecionados (com a etapa e quantos Shorts), janelas abertas, se tem lote rodando, os **últimos cliques** (quais botões você apertou, em qual janela), os **erros que aconteceram na tela** e o fim do registro de erros (`studio.log`).
- **Nada pessoal vai para o GitHub** (ele é público): antes de montar o relato, o Studio troca a sua pasta de usuário por `%USERPROFILE%`, o seu nome de usuário do Windows por `%USERNAME%`, o nome do computador por `%COMPUTERNAME%`, esconde e-mails e qualquer coisa com cara de senha ou chave (tokens, `senha=...`, `Bearer ...`). Isso vale para o texto, os cliques e o log. Mesmo assim, confira no navegador antes de clicar em Create.
- Ao clicar em **Enviar**, ele guarda uma cópia em `%LOCALAPPDATA%\FamosoZora Studio\bugs` e **abre o navegador com uma "issue" do GitHub já preenchida** (com a etiqueta `bug-do-app`). É só conferir e clicar em **Create**. Nenhuma senha fica guardada no app.
- **Antes de cada versão nova**, o Claude lê essas issues, investiga e corrige o que der (a regra ficou escrita no `CLAUDE.md`).
- Os erros que acontecem dentro de um botão agora também vão para o `studio.log` (antes sumiam no app instalado).
- Arquivos novos: `app/nucleo/relato_bug.py` (monta o relato) e `app/interface/reportar_bug.py` (a janela e o botão direito).

### Excluir precisava de 2 ou 3 cliques
- **Problema:** ao excluir um Short ou um vídeo pelo Studio, às vezes ele não sumia e era preciso mandar excluir de novo, 2 ou 3 vezes.
- **Causa:** no Windows, logo depois de um vídeo ser gerado ou aparecer numa pasta aberta, algum programa (o Explorer fazendo a miniatura, o antivírus, a busca do Windows) ainda segura o arquivo por um instante. O Studio tentava mandar para a Lixeira **uma vez só** e desistia. Pior: mandava todos os itens de uma vez, então um arquivo preso fazia os outros ficarem também.
- **Conserto** (`app/nucleo/limpeza.py`): agora manda **um item por vez** (um arquivo preso não segura os outros) e, se sobrar algum, **espera um pouco e tenta de novo sozinho** (até 4 tentativas, uns 2,5 segundos no total). Continua indo tudo para a Lixeira: nada é apagado de vez.

### Publicar com vários vídeos selecionados só pegava um
- **Problema:** com 5 vídeos selecionados na tela Shorts, o "Publicar os Shorts prontos" mostrava só os Shorts do primeiro vídeo.
- **Causa:** o botão Publicar só olhava o primeiro vídeo da seleção.
- **Conserto** (`app/interface/aba_shorts.py` e `app/interface/janela_principal.py`): com vários selecionados, a revisão junta os Shorts prontos de **todos eles**, um por dia, começando pelo vídeo mais antigo. O botão direito com vários selecionados também ganhou "📅 Publicar os Shorts dos N selecionados".

### A tecla Delete não excluía
- **Problema:** apertar Delete com um vídeo selecionado não fazia nada.
- **Causa:** na lista de projetos, o Delete só funcionava se a lista estivesse com o foco do teclado; depois de clicar num botão, no painel da direita ou trocar de tela, o foco saía dela. E na lista de Shorts do editor de legendas o Delete nem estava ligado.
- **Conserto:** nas telas Shorts e Vídeos longos, o Delete agora abre o Excluir do que está selecionado **em qualquer lugar da janela** (`app/interface/janela_principal.py`). Numa caixa de texto ele continua só apagando a letra. No editor de legendas, Delete na **lista de Shorts** (esquerda) exclui o Short; na legenda continua excluindo a linha.

### Revisar legendas abria várias janelas iguais
- **Problema:** clicando várias vezes para revisar as legendas do mesmo vídeo, abria uma janela nova a cada clique.
- **Conserto** (`app/interface/editor_legendas.py`): o Studio lembra quais editores estão abertos. Se o daquele vídeo já está aberto, ele **só traz a janela para a frente** (e volta se estava minimizada). Vale para a tela Shorts e para o botão Revisar da janela do lote. Depois de fechar, o próximo clique abre normalmente.

## [1.6.2] - 2026-11-18

Versão de **correção e velocidade**: lote mais rápido e legenda fora do tempo em Short longo.

### Legenda toda fora do tempo em Short longo
- **Problema:** um Short de mais de 2 minutos saiu com a legenda inteira fora do tempo (os mais curtos estavam certos). Gerar de novo não adiantava.
- **Causa:** no PC com placa NVIDIA, cada corte é transcrito de novo com o modelo mais preciso. Essa segunda transcrição usava opções diferentes da primeira (sem o filtro que pula os silêncios e "lembrando" o trecho anterior). Em trecho longo, com barulho de jogo e música, o Whisper ia "escorregando" os tempos a cada pedaço de 30 s. E o resultado ficava guardado em `retranscricao_cache.json`, então gerar de novo reaproveitava os tempos errados.
- **Consertos** (`app/shorts/legendas.py`):
  - a segunda transcrição usa as **mesmas opções da transcrição do vídeo** (com o filtro de silêncio);
  - **conferência:** os tempos da segunda transcrição são comparados com os da primeira, em pedaços de 30 s. Se em algum pedaço as palavras ficaram, no meio, mais de 1 s fora do lugar, o Studio usa a transcrição original naquele Short;
  - o `retranscricao_cache.json` ganhou número de versão (2). O antigo vira `retranscricao_cache.bak.json` e é refeito sozinho.
- **Para consertar o Short que saiu errado:** no editor, botão direito no Short → **Renderizar de novo**. Se você já tinha revisado a legenda à mão, use antes **Voltar ao original**, porque a legenda revisada mantém os tempos que estavam nela.
- Testes novos em `testes/test_1_6_0.py`.

### O lote ficou mais rápido: duas linhas ao mesmo tempo
- **Antes:** o lote fazia tudo em fila. Enquanto o Claude pensava (1 a 5 minutos por vídeo), o PC ficava parado; enquanto o PC renderizava, o Claude ficava parado.
- **Agora** (`app/shorts/lote.py`) o lote trabalha em **duas linhas ao mesmo tempo**:
  - **linha 1:** transcreve e pede os cortes ao Claude, um vídeo depois do outro;
  - **linha 2:** gera os Shorts dos vídeos que já têm os cortes, na ordem do lote.
- Enquanto um vídeo renderiza, o próximo já está sendo transcrito ou com o Claude. Com vários vídeos, o tempo de espera do Claude some quase todo (só o primeiro vídeo espera).
- Um vídeo com os cortes prontos esperando a vez aparece como **⏳ na fila** com o detalhe "cortes prontos: esperando a vez de renderizar".
- Os Shorts continuam sendo gerados **um vídeo por vez** (dois ao mesmo tempo disputariam o processador e a placa de vídeo, e cada um ficaria mais lento).
- Pausar, Cancelar, "Tentar de novo só este" e "Continuar de onde parou" funcionam igual, com as duas linhas.
- Testes novos: o Claude do próximo vídeo roda enquanto o anterior renderiza, e cancelar com as duas linhas rodando para as duas.

### O tempo do lote ficava parado
- **Problema:** enquanto o Claude escolhia os cortes, a tela do lote mostrava "0 s passados" e o tempo não andava. Parecia que o lote tinha travado.
- **Causa:** o relógio só andava quando a etapa dava notícia, e o Claude passa minutos pensando sem dar notícia.
- **Conserto** (`app/shorts/lote.py`): o relógio agora anda sozinho, a cada segundo. O tempo de cada vídeo também aparece enquanto ele roda, na coluna **Tempo**, e não só no fim.
- A coluna **Detalhe** da etapa dos cortes avisa: "costuma levar de 1 a 5 min por parte".
- Teste novo em `testes/test_1_6_0.py`.

## [1.6.1] - 2026-11-17

Versão de **correção**.

### Escolher vários vídeos para transcrever
- **Problema:** a janela que abre no botão **1 Transcrever vídeo novo** (e no "Transcrever a live" dos vídeos longos) só deixava escolher **um** vídeo.
- **Conserto:** agora dá para escolher **vários** de uma vez: `Ctrl` + clique em cada um, `Shift` + clique para um intervalo ou `Ctrl` + `A` para todos da pasta. Eles são transcritos um depois do outro, na mesma janela preta (como já acontecia ao arrastar vários vídeos). Função nova `escolher_arquivos` em `app/nucleo/comum.py`.
- `docs/COMO USAR.md` (passo 1) explica como escolher vários.
- Teste novo em `testes/test_1_6_0.py`.

## [1.6.0] - 2026-11-17

Versão para **gerar os Shorts de vários vídeos de uma vez** (lote).

### Selecionar vários vídeos (tela Shorts e Vídeos longos)
- **Caixinha de marcar** em cada linha (coluna ☐/☑). Clicar na caixinha marca ou desmarca só aquele vídeo, sem tirar os outros.
- **`Ctrl` + clique** marca um a um e **`Shift` + clique** marca o intervalo (do último clique até o vídeo clicado). `Ctrl` + `Shift` soma o intervalo ao que já estava marcado.
- Botões **"Selecionar todos"** e **"Limpar seleção"** em cima da lista, e um **contador discreto** ("3 vídeos selecionados"). A caixinha do cabeçalho também marca/desmarca todos.
- Depois de "Limpar seleção", a lista não volta a marcar o primeiro vídeo sozinha quando se atualiza.
- Duplo clique na caixinha só marca/desmarca (não dispara o próximo passo sem querer).
- **Coluna "Etapa"** na tela Shorts: não transcrito · transcrito · com cortes · com Shorts.
- Com **2 ou mais** vídeos marcados na tela Shorts, o botão laranja vira **"Gerar Shorts dos selecionados (N)"** e o cartão mostra os nomes escolhidos. Com 1 vídeo, tudo continua como antes.
- As colunas ficaram um pouco mais estreitas para tudo continuar cabendo em telas de 1366×768.
- A regra da seleção ficou num arquivo novo, sem tela (`app/nucleo/selecao.py`), para dar para testar.

### Preparar lote (tudo perguntado no começo)
- Nova janela **"Preparar lote"** (`app/interface/janela_preparar_lote.py`), que abre pelo botão laranja **"Gerar Shorts dos selecionados (N)"**:
  - lista dos vídeos com **o que vai ser feito** em cada um (ex.: "transcrever → cortes com o Claude → gerar Shorts", ou só "gerar Shorts");
  - **ordem:** arraste a linha para cima ou para baixo, ou use **▲ Subir / ▼ Descer**. O padrão é a ordem da lista;
  - **vídeo que já tem Shorts:** começa como **Pular**. Dá para trocar por **Gerar de novo** (clique na coluna "Já tem Shorts?" ou nos botões), com a opção **"aplicar a todos"**. "Gerar de novo" manda os Shorts antigos para a **Lixeira**;
  - **área da câmera:** todos usam a **área padrão**. Se ela ainda não foi marcada, aparece o botão **"Marcar agora"** (vale para todos); dá para mudar pelo **"Mudar..."**. A janela percebe sozinha quando a área foi salva;
  - **sem placa NVIDIA** (notebook): aviso de que o lote vai demorar mais;
  - **sem o Claude Code:** aviso em vermelho explicando o que fazer, e o botão **Começar** fica desligado (só quando algum vídeo ainda precisa dos cortes);
  - botão **Começar**. Depois dele, o lote não pergunta mais nada.

### Rodar o lote
- **Motor do lote novo** (`app/shorts/lote.py`), sem janelas: um vídeo depois do outro, **transcrever** (se ainda não foi) → **pedir os cortes ao Claude** (se ainda não tem) → **gerar os Shorts**. Cada vídeo continua sendo um projeto separado (a sua pasta, os seus Shorts, o seu `cortes.json`).
- Roda **em segundo plano**: a janela do Studio não trava. A transcrição e a geração dos Shorts rodam em processos **escondidos** (sem a janela preta); o Studio lê o progresso deles.
- **Tela do lote** (`app/interface/janela_lote.py`): cada vídeo com a sua etapa (⏳ na fila · 🎙 transcrevendo · ✂ cortando · 🎬 renderizando · ✅ pronto · ❌ erro · ⏭ pulado), o detalhe (ex.: "Short 3 de 8"), quantos Shorts e quanto tempo levou; **barra geral** com a porcentagem, o **tempo estimado** e o tempo passado.
- **Pausar** (termina a etapa que está rodando e espera), **Continuar** e **Cancelar** (pede confirmação, para na hora sem deixar arquivo quebrado: apaga o Short que estava pela metade e o arquivo temporário da legenda; os Shorts que já ficaram prontos continuam).
- Pode **fechar a tela do lote**: ele continua. Para ver de novo, o botão laranja da tela Shorts vira **"Ver o lote em andamento"**.
- **Vídeo com erro:** o lote guarda o erro (em português) e segue para o próximo. No fim, selecione o vídeo e clique em **"Tentar de novo só este"**.
- **Fechou o app ou o PC desligou:** o estado fica em `configuracoes\lote.json` (com número de versão), gravado a cada passo. Ao abrir de novo, o Studio pergunta **"Continuar o lote de onde parou?"**. Nada que já estava pronto é refeito. Se você fechar o Studio com um lote rodando, ele pergunta antes e para a etapa atual direitinho.
- **Só um lote por vez:** enquanto um roda, não dá para começar outro.
- A transcrição ganhou a opção `--sem-perguntas` (usada pelo lote) e as partes do programa que rodam separadas agora avisam com um código de erro quando falham (o lote usa isso para saber que aquele vídeo deu erro).

### Resumo no fim
- A tela do lote vira o **resumo**: "Lote pronto: 14 Shorts de 3 vídeo(s)", quanto tempo levou, quantos Shorts de cada vídeo e quais deram erro (o primeiro com erro já fica selecionado, com a mensagem embaixo).
- Botão **"✏ Revisar"** (ou duplo clique no vídeo): abre o editor de Shorts daquele projeto.
- **Notificação discreta no canto** quando o lote termina, mesmo com a tela do lote fechada: "Lote pronto: 14 Shorts de 3 vídeos".
- **Nada é publicado sozinho.** Os Shorts ficam prontos para você revisar.

### Fechamento
- `app/versao.py` → **1.6.0**.
- `docs/COMO USAR.md`: seção nova **"Gerar Shorts de vários vídeos de uma vez"** (passo a passo), duas linhas novas em "Problemas comuns", o `lote.json` em "Onde fica cada coisa" e o "refazer todos" indo para a Lixeira.
- `README.md`: os arquivos novos no mapa "quero mudar X → abra Y".
- **Instalador:** nenhuma biblioteca nova (o lote usa só o que já vinha, como o `Send2Trash`). O teste do instalador (`build/montar_app.ps1`) agora abre também os módulos novos. O `.github/workflows/build.yml` não mudou.

### Consertos achados nos testes
- Projeto com transcrição, mas sem o texto para o Claude, não é mais transcrito de novo à toa quando já tem cortes.
- Erros técnicos comuns do lote viram explicação em português (sem internet para baixar o modelo do Whisper, falta de memória, disco cheio).
- Enquanto o lote roda, a limpeza da memória é feita pela linha da tela (antes, raramente, a tela podia travar alguns segundos depois de fechar uma janela).
- As colunas da tela do lote e da janela Preparar lote ficaram mais largas (os textos não aparecem mais cortados), e a coluna "Etapa" mostra "não transcrito" inteiro.

### Lixeira no "refazer todos"
- No botão **Gerar Shorts** de um vídeo só, a opção **SIM = refazer todos** agora manda os Shorts antigos para a **Lixeira** (antes iam para a pasta `antigos` do projeto). Se não conseguir mandar (vídeo aberto em outro programa), avisa e não refaz.

### Documentos antigos
- Tiradas as menções aos serviços de publicação que não são mais usados do `CHANGELOG.md` e dos documentos de diagnóstico e testes das versões 1.3.0 e 1.5.0.

### Documentos
- Novo `docs/DIAGNOSTICO-selecao-multipla.md`: por que hoje não dá para gerar de vários vídeos, como cada etapa funciona, o que pergunta no meio do caminho, riscos, a ordem sugerida e as decisões aprovadas.

### Testes
- Novo `testes/test_1_6_0.py`: clique simples, Ctrl, Shift, Ctrl+Shift, caixinha, todos, nenhum, contador, a coluna Etapa e o lote com o Claude e o Whisper falsos: montar o lote na ordem, cada vídeo no seu projeto, pular vídeo com erro, "Tentar de novo só este", Pular / Gerar de novo (Lixeira), cancelar no meio sem arquivo quebrado (inclusive parando um processo de verdade), pausar e continuar, fechar o app no meio, salvar e retomar o `lote.json`, migração do formato antigo com `lote.bak.json`, dois lotes ao mesmo tempo e tempo estimado.
- Novo `testes/test_ponta_a_ponta_lote.py` (lento): 3 vídeos de amostra de 20 s feitos com o ffmpeg (um sem transcrição, um sem cortes e um que já tinha Shorts, com "Gerar de novo"), sem área da câmera marcada e sem placa NVIDIA, rodando o lote de verdade com o Claude falso; e um 4º vídeo cancelado no meio da geração de verdade, conferindo que não sobra arquivo quebrado. Usa o Whisper de verdade quando consegue baixar o modelo.
- Novo `docs/TESTES-1.6.0.md` com a tabela de resultados e o que conferir no seu PC.
- `testes/test_telas.py`: o caminho inteiro pela tela (selecionar 3 vídeos → Preparar lote → Começar → resumo → Revisar → Tentar de novo), a pergunta "Continuar o lote de onde parou?" e se as janelas novas cabem em 1366×768.
- `testes/test_telas.py`: teste novo que clica na lista de verdade (caixinha, Ctrl, Shift, Selecionar todos, Limpar) e confere o botão laranja do lote.

## [1.5.1] - 2026-11-17

Versão de **correções** nos Shorts.

### Legenda adiantada no silêncio
- **Problema:** às vezes o vídeo estava em silêncio e a legenda da próxima fala já aparecia, bem antes da hora.
- **Causas e consertos** (`app/shorts/legendas.py`):
  - o Whisper às vezes marca o começo de uma palavra muito antes de ela ser falada (em geral a primeira depois de um silêncio). Agora uma palavra não pode durar mais que o razoável para o tamanho dela (mínimo 0,6 s; mais letras, mais tempo): se passar, o começo vai para perto do fim;
  - palavra que o Claude acrescentou na legenda corrigida e o Whisper não tinha ouvido era espalhada pelo silêncio inteiro antes da fala. Agora ela fica colada na fala que vem depois (0,35 s por palavra);
  - trecho que o Claude reescreveu e que tinha uma pausa no meio (mais de 0,6 s) era espalhado por cima da pausa. Agora as palavras são repartidas só pelo tempo em que há fala.
- **Para os Shorts que já existem:** gere de novo (**3 Gerar Shorts → SIM**, ou botão direito no Short → Renderizar de novo). Não precisa transcrever de novo nem chamar o Claude. Short com legenda **revisada à mão** mantém os tempos da sua revisão: nesse caso, botão direito no Short → Voltar ao original, ou acerte o tempo da linha com duplo clique.

### Título dos Shorts sem o nome do vídeo no final
- **Problema:** desde a 1.5.0 os títulos vinham com o nome do vídeo/live colado no fim (o pedido automático passou a informar o nome da live e a regra dizia "se for série, cite o episódio").
- O pedido ao Claude (o automático e o de copiar e colar) e as diretrizes do canal agora dizem: título **só sobre o que acontece no corte**, sem o nome do vídeo, da live, do episódio nem do canal.
- **Segurança:** se mesmo assim o título vier terminando com o nome do vídeo depois de " - ", " | ", ":", "#" ou entre parênteses, o Studio tira sozinho ao receber os cortes. Nome que faz parte da frase ("Explodi a bike no Bully") não é mexido.
- **Shorts já gerados:** a tela de **Publicar** já mostra o título limpo. O título que aparece dentro do vídeo e o nome do arquivo só mudam se você pedir os cortes de novo.

### Testes
- Testes novos para os três casos da legenda e para a limpeza dos títulos.

## [1.5.0] - 2026-11-16

Versão de **publicação e interface nova**: o Studio ganhou o visual cinza e laranja com barra lateral, o editor de Shorts virou "duplo clique e botão direito", dá para excluir projetos pelo app (sempre para a Lixeira), o Claude do seu PC escolhe os cortes, edita o vídeo longo e **agenda no YouTube** com um clique, e o vídeo longo perdeu o gancho e ganhou o **outro** no final.

### Interface nova (cinza + laranja)
- **Todas as cores num arquivo só:** `app/interface/tema.py`. Fundo `#1F1E1D`, painéis `#2B2A28`, bordas `#3A3936`, texto `#ECEAE4`, texto secundário `#A8A49B`, laranja `#D97757` (botão principal, tela ativa, barra de progresso), laranja do mouse `#E08A6D`, verde `#7FB069` (sucesso) e vermelho `#D9534F` (só excluir e erro). As cores que estavam espalhadas em 12 arquivos agora vêm do tema.
- **Barra lateral** no lugar das abas: **Início · Shorts · Vídeos longos · Publicação · Configurações** (atalhos `Ctrl+1` a `Ctrl+5`). O Studio lembra a última tela aberta.
- **Início:** mostra o que está pendente: vídeos para transcrever (inclusive os que estão na pasta `videos` e ainda não viraram projeto), Shorts para fazer/revisar/publicar, vídeos longos esperando revisão e os próximos agendamentos. Clicar num item leva para a tela certa com o projeto já selecionado.
- **Cartões de projeto** com **miniatura** do vídeo (gerada sozinha com o ffmpeg, arquivo `miniatura.png` no projeto), nome, quantos Shorts, quantos publicados e o status.
- **Uma ação principal por tela, em laranja:** ao lado da lista fica o projeto selecionado com um único botão laranja que faz o **próximo passo** (ex.: "Gerar os Shorts"). Os outros passos ficam em botões discretos. Duplo clique no projeto faz o próximo passo.
- **Configurações** virou uma tela (antes era o botão "Menu"): pasta de trabalho, legenda e Shorts, músicas e efeitos, atualizações e ajuda. "Marcar câmera e gameplay" foi para lá.
- **Abre sempre maximizada**, no monitor onde estava da última vez. `F11` = tela cheia sem bordas; `Esc` sai da tela cheia. Se o monitor de antes não existir mais, abre no principal.
- **Arrastar e soltar:** arraste um ou vários vídeos para a janela e cada um vira um projeto (o Studio já abre a transcrição). Também tem o botão **"+ Adicionar vídeo"** no Início. Usa a biblioteca nova `tkinterdnd2`; se ela faltar, o resto funciona normal.
- **A transcrição aceita vários vídeos de uma vez** (um depois do outro, na mesma janela). Se você disser "não" para um vídeo, ele pula para o próximo em vez de fechar.
- **Estados vazios explicando o próximo passo** (ex.: "Nenhum vídeo ainda. Arraste um vídeo para esta janela ou clique em Adicionar vídeo.").
- **Notificações discretas no canto** (`app/interface/notificacao.py`) no lugar de algumas janelas de aviso que travavam a tela (ex.: "Limpar projeto" e "Colar edicao.json" quando dá tudo certo).
- Pasta nova `outro\` na pasta de trabalho, com `LEIA-ME.txt` (usada pelos vídeos longos), e pasta `publicar\` (pacotes de postagem).

### Editor de Shorts: duplo clique, botão direito e atalhos
- **Sumiram as fileiras de botões.** Embaixo ficam só **Salvar**, **Renderizar** e **Publicar** (laranja). O resto está no botão direito e nos atalhos.
- **Duplo clique** numa linha da legenda edita o texto ali mesmo (**Enter** salva, **Esc** cancela). Duplo clique no **Início** ou no **Fim** edita o tempo (ex.: `12:03.5`); o app não deixa o tempo invadir a linha de cima ou de baixo. Duplo clique em **Quem fala** abre a lista de pessoas.
- **Botão direito numa linha:** ▶ Ouvir este trecho · Assistir este trecho (vídeo) · ✏ Editar texto · Editar tempo › · 🗣 Trocar quem fala › (lista de pessoas, com ✓ em quem está) · 🔇 Censurar palavra › (as palavras da linha, com ✓ nas censuradas) · Sempre censurar (pôr na lista) › · ➕ Inserir linha abaixo · 🗑 Excluir linha · Desfazer.
- **Botão direito na caixa da linha:** censurar / tirar a censura da palavra clicada, ou pôr na lista.
- **Inserir linha:** cria uma linha nova logo abaixo, no espaço até a próxima fala (se não tiver espaço, divide o finalzinho da linha de cima), já abrindo para você digitar. Esc cancela e a linha some.
- **Botão direito na música:** Ouvir · Trocar · Sortear outra do clima · Volume · Excluir (também pelo botão "Opções da música ▾"). **Num efeito:** ouvir sozinho, ouvir o trecho com o efeito, trocar, volume, mudar o tempo, excluir. Duplo clique num efeito toca ele; `Delete` exclui.
- **Botão direito no Short da lista:** Abrir (assistir) · Renderizar de novo · Publicar · Abrir pasta · Voltar ao original · **Excluir este Short** (vai para a Lixeira, sai da lista de publicação e o corte não é gerado de novo; a transcrição e os outros Shorts ficam). Duplo clique no Short = assistir.
- **Atalhos:** `Ctrl+S` salvar, `Ctrl+Z` desfazer, `Espaço` tocar/parar o áudio da linha (dentro do Studio, sem abrir o player), `Delete` excluir linha, `F2` (ou `Enter`) editar. Os atalhos não atrapalham quando você está digitando.
- **Dica discreta no rodapé** nas 5 primeiras vezes que o editor abre.
- O editor abre num tamanho que cabe em telas de 1366×768.
- "Possível erro de português" agora aparece em amarelo (vermelho fica só para erro e excluir).
- **Lixeira:** agora usa a biblioteca `send2trash` (a função antiga do Windows fica de reserva). Se não conseguir mandar para a Lixeira, o arquivo **fica**: nada é apagado de vez.

### Excluir projetos e vídeos pelo app
- **Botão direito num projeto** (telas Shorts e Vídeos longos) abre o menu com os passos do projeto e **🗑 Excluir...**. Também dá para apertar `Delete` ou o botão "Excluir..." ao lado da lista.
- A janela de confirmação oferece:
  - **Só os Shorts gerados** (mantém transcrição, cortes e edições; dá para gerar de novo). Na tela de vídeos longos: **Só o episódio gerado**;
  - **Projeto inteiro** (Shorts, episódio, transcrição, cortes e edições; o vídeo original fica);
  - **Projeto + vídeo original**, com aviso em **vermelho** mostrando o caminho do vídeo, e uma segunda confirmação.
- Mostra **quanto espaço vai liberar** em cada opção.
- Avisa se o vídeo original está dentro da pasta do projeto (aí ele vai junto com "Projeto inteiro").
- **Seleção múltipla:** `Ctrl` + clique ou `Shift` + clique para escolher vários projetos e excluir todos de uma vez.
- **Sempre vai para a Lixeira** (biblioteca `send2trash`), nunca apaga de vez. Se não der (vídeo aberto no player), o app avisa em português e não apaga nada.
- **Início:** botão direito num vídeo da pasta `videos` que ainda não virou projeto: Transcrever · Mostrar na pasta · Excluir vídeo (Lixeira).
- O botão antigo "Limpar projeto (depois de postar)" deu lugar ao **Excluir...** (a opção "Só os Shorts gerados" / "Só o episódio" faz o papel da limpeza).

### Publicação no YouTube pelo Claude no seu computador
- A janela antiga de copiar textos para o YouTube, TikTok e Instagram deu lugar à publicação pelo **Claude no seu PC**, que agenda pelo **YouTube Studio no seu Chrome**.
- **Dois jeitos** (Configurações → Claude): **Claude Code + Claude in Chrome** (o Studio abre o `claude --chrome` já com o pedido e ele agenda sozinho) ou **Cowork / app do Claude** (o Studio copia o pedido e abre o app; você cola e envia). O padrão é **Automático**: Claude Code se estiver instalado, senão Cowork. Botão **"Testar: achar o Claude neste computador"**.
- **Tela de revisão antes de publicar:** título (com contador até 100 caracteres), data e hora (horário de Brasília, mostra o dia da semana), descrição, tags, playlist (lembra a última) e thumb (vídeo longo). **Nada é publicado sem o clique em "Confirmar e publicar".** O app não deixa confirmar com título vazio ou grande demais, data que já passou ou dois Shorts no mesmo dia.
- **Horário automático dos Shorts:** **12:00 de Brasília**, **um por dia**, no dia **depois do último Short já agendado** (nunca com menos de 1 hora de antecedência). Vídeo longo: você escolhe; a sugestão vem do `config.json` (`publicar_longo_hora`, padrão 18:00, e `publicar_longo_daqui_a_dias`, padrão 1).
- **Botões de publicar:** "Publicar" no editor e no botão direito do Short; **"5 Publicar os Shorts prontos"** (todos os prontos do vídeo); **"Publicar todos os Shorts prontos"** na tela Publicação (todos os vídeos, um por dia).
- **Pacote de postagem** em `publicar\<data> <título>\`: o MP4 final (ligado ao original, sem gastar disco, quando dá; senão copiado), `thumb.png`, `dados.txt` (título, descrição, tags, playlist, data e hora) e `dados.json`. Botão direito na fila → **"Copiar pedido para o Claude"**.
- **Fila de publicação** em `configuracoes\fila_publicacao.json` (pasta de trabalho), com a situação de cada vídeo: na fila · com o Claude · agendado · no ar · erro, e o link do YouTube. Sobrevive a fechar o app: ao abrir, o Studio confere e continua de onde parou. Gravação segura (arquivo temporário + troca), com versão e migração automática (cópia `.bak.json`).
- **O Studio sabe quando o Claude terminou:** o pedido manda o Claude gravar `resultado.json` no pacote (`{"status": "agendado", "link": ...}`). O Studio confere a cada poucos segundos e avisa no canto ("Agendado: ... qua 18/11 às 12:00"). Sem resposta em 12 horas, o item vira erro com a explicação. Passou do horário, vira "no ar".
- **Tela Publicação:** a fila com cores por situação, o motivo do erro embaixo e o botão direito: abrir no YouTube, abrir o pacote, assistir, mostrar na pasta, copiar pedido, mandar de novo, marcar como agendado (cola o link) ou publicado, tirar da fila (avisa que isso não cancela no YouTube).
- Quando um Short é agendado, o projeto marca como **publicado** (a coluna "Publicados" da lista). O vídeo longo agendado vira o **link do vídeo completo** dos Shorts, se ainda não tiver um.
- **Um Short conta como publicado quando saiu nas redes ativas** (`"redes"` no `config.json`, padrão só `["youtube"]`). Antes precisava estar marcado nas 3 redes.
- O pedido de cortes ao Claude agora pede textos **só para o YouTube** (título até 100 caracteres, descrição com `{link}`, tags). O `textos_para_postar.txt` não tem mais TikTok e Instagram.
- **Excluir avisa** se algum vídeo do projeto ainda está na fila e não saiu.
- Guia novo: **`docs/PUBLICAR.md`** (o que instalar, como funciona a fila, o que fazer quando dá erro).

### Pedir cortes e edição ao Claude com um clique
- **"Gerar cortes com o Claude"** (Shorts) e **"Editar com o Claude"** (vídeo longo): o Studio manda a transcrição + as diretrizes do canal + o formato do arquivo para o **Claude Code do seu PC** (modo sem janela, `claude -p`, com a sua assinatura) e recebe o JSON sozinho. **Sem copiar e colar.**
- **Janela de progresso** com barra, o que está acontecendo, o tempo passando e o botão **Cancelar** (fecha o Claude na hora; nada muda no projeto). O Studio continua usável enquanto isso.
- **Erro de rede:** tenta de novo sozinho, **até 3 vezes** (com uma pausa entre as tentativas).
- **Live longa demais para um pedido só:** a transcrição é dividida em partes (sem cortar fala no meio) e as respostas são juntadas. Cortes repetidos na emenda entre partes: fica o de nota maior. No vídeo longo, no fim vai um pedido curto com o resumo dos capítulos para o título, a descrição e as tags.
- **Confere o JSON que voltou** (tempos dentro do vídeo, fim depois do início, Short de 5 s a 3 min, título até 100 caracteres...). Se vier quebrado, **pede de novo uma vez**, explicando o erro; se vier errado de novo, avisa em português e não muda nada.
- O arquivo anterior **não se perde**: vira `cortes_anterior.json` / `edicao_anterior.json`. Se já existir, o Studio pergunta antes de pedir de novo.
- **Sem o Claude Code instalado,** os botões fazem do jeito antigo (copiam o pedido para colar no Claude). O jeito antigo também está no botão direito do projeto: "Copiar pedido de cortes" / "Copiar pedido de edição".
- O aviso de custo do plano não entrou: ele era para o caminho da API paga da Anthropic, e o Studio usa o Claude Code com a sua assinatura (sem custo por pedido).
- Configurações novas (opcionais) no `config.json`: `modelo_claude` (vazio = o padrão do Claude Code) e `claude_limite_caracteres` (tamanho de cada parte da transcrição; padrão 250 mil caracteres).

### Vídeos longos: sem gancho, com intro e outro
- **Sem gancho inicial:** o episódio começa normal, do começo, **mantendo a intro**. A "abertura" (cold open) saiu do vídeo longo (nos Shorts ela continua).
- **`edicao.json` versão 2** (formato novo): `{"versao": 2, "remover": [{"inicio", "fim", "motivo"}], "capitulos": [{"tempo", "titulo"}], "titulo", "descricao", "tags", ...}`. Os projetos antigos são **convertidos sozinhos** na primeira vez que abrem, com cópia de segurança `edicao.bak.json` (a abertura antiga é descartada).
- **Pedido ao Claude no estilo programa de TV:** sem picotar, cortes só onde realmente não acontece nada (espera, menu, tela parada, papo sem nada), manter a intro, sem gancho. As diretrizes do canal foram atualizadas.
- **Transições suaves:** cada emenda (onde saiu um trecho) ganha um fade curto (`episodio_fade_emenda` no `config.json`, padrão 0,2 s; 0 = corte seco). Trecho muito curto não ganha fade, para não piscar.
- **Outro padrão no final de todo vídeo longo:**
  - pasta nova **`outro\`** na pasta de trabalho, com `LEIA-ME.txt`; você coloca lá o seu outro (ex.: `outro.mp4`). Se tiver mais de um, vale o primeiro em ordem alfabética;
  - no render, o Studio junta o outro no final com uma **transição curta (xfade no vídeo + acrossfade no áudio)**, de 0,6 s (`outro_transicao` no `config.json`);
  - se a **resolução, o FPS ou o áudio** do outro forem diferentes, ele é **convertido na hora** para combinar com o episódio. Outro sem áudio ganha silêncio;
  - opção por vídeo **"Incluir o outro no final"** (ligada por padrão), na revisão. Pasta vazia: avisa e gera sem outro;
  - **dica no editor:** o outro precisa ter de **5 a 20 segundos** para dar para pôr a tela final do YouTube (o Studio avisa se estiver fora disso);
  - a duração do outro conta nos capítulos (a regra "capítulo a menos de 10 s do fim" agora olha o vídeo com o outro).
- **Tela de revisão nova:**
  - **linha do tempo** do vídeo inteiro com os trechos que saem (laranja), os que você mandou manter (cinza) e os capítulos; clicar num trecho acha ele na lista;
  - **botão direito** num trecho (na lista ou na linha do tempo): ▶ Ouvir o trecho que sai (abre o primeiro minuto do trecho no player) · ▶ Ouvir a emenda (como fica) · **Manter este trecho** · **Remover este trecho**. Duplo clique = ouvir o trecho que sai;
  - os capítulos vão para a descrição;
  - embaixo: Gerar prévia, **Mais opções ▾** (ouvir emenda, pedir de novo ao Claude, colar edicao.json, abrir pasta), **Publicar** e **Gerar episódio** (laranja). Cabe em telas de 1366×768.
- **Publicar o vídeo longo** igual aos Shorts: botão **Publicar** (na revisão, no botão direito do projeto e no passo "4 Publicar o episódio"), revisão, horário (sugestão do `config.json`), fila. A descrição já vai com os capítulos (no tempo do episódio editado). Depois de agendado, o projeto mostra "✓ Publicado" e o link vira o "link do vídeo completo" dos Shorts.

### Testes, instalador e documentação
- **Testes novos** (`testes/test_1_5_0.py`, `testes/test_ponta_a_ponta_longo.py` e mais telas em `testes/test_telas.py`): próximo dia livre às 12:00 de Brasília, fila (situações e retomada depois de fechar o app), pacote de postagem, envio ao Claude Code e ao Cowork (com respostas falsas, sem publicar nada), Lixeira, exclusão, edição da legenda (inserir, excluir, mudar o tempo), Claude sem janela (tentativas, cancelar, JSON quebrado, partes), migração do `edicao.json`, outro com resolução/FPS/áudio diferentes (vídeo e outro de amostra gerados com o ffmpeg) e um teste que confere se tudo cabe numa tela de **1366×768**. Resultado em `docs/TESTES-1.5.0.md`.
- Para caber em 1366×768: a lista de projetos encolhe, "Abrir pasta" e "Excluir" ficam lado a lado e o link do vídeo completo virou um texto clicável no cartão do projeto.
- **Instalador:** leva a pasta nova `publicacao\`, o guia `PUBLICAR.md` e as bibliotecas novas (`tkinterdnd2` e `Send2Trash`, pelo `requirements.txt`); o teste do instalador agora abre também os módulos novos. As pastas `outro\` e `publicar\` ficam na pasta de trabalho e o Studio cria sozinho ao abrir.
- **Bibliotecas do plano que não entraram:** `keyring` e o cliente do Google. Com a API do YouTube fora, o Studio não guarda nenhuma chave nem senha.
- **Docs:** `COMO USAR.md` reescrito (barra lateral, tabela de botão direito e atalhos, excluir, publicar, pasta `outro\`, edição do vídeo longo com o Claude), `PUBLICAR.md` novo, `README.md` (mapa "quero mudar X → abra Y" com os arquivos novos) e as diretrizes do canal (vídeo longo sem gancho).
- `app/versao.py` → **1.5.0**.

### Documentação
- Novo `docs/DIAGNOSTICO-1.5.0.md`: como o app está hoje (interface, pedidos ao Claude, publicação, vídeos longos, botões do editor), riscos e a ordem sugerida para a versão 1.5.0.

## [1.4.0] - 2026-11-16

Versão de **edição de áudio e falantes**: cada pessoa tem nome e cor, o Claude escolhe só os cortes que valem a pena (sem número fixo), a música combina com o clima do corte e entram efeitos sonoros. Tudo pode ser ligado, trocado ou excluído Short por Short no editor, sem refazer a transcrição nem chamar o Claude de novo.

### Falantes com nome e cor
- **Regra nova:** fala sem dono = **FamosoZora, em branco**. A regra antiga "quem fala mais no Short fica branco" deixou de existir (antes, se um amigo falasse mais, ele ficava branco e você ciano).
- **Cadastro de pessoas** (`pessoas.json`), que vale para todos os projetos: *Menu → Pessoas e cores da legenda*. Dá para criar, renomear, mudar a cor, excluir e escolher quem é a pessoa **padrão** (a que fica com as falas sem dono). A pessoa padrão não pode ser excluída.
  - O cadastro que vem com o programa fica em `app\padrao\pessoas.json`; o deste PC, em `%LOCALAPPDATA%\FamosoZora Studio\configuracoes\pessoas.json`.
  - Ao renomear uma pessoa, o nome também muda nos projetos que já usavam o nome antigo.
- **Editor de legendas com abas:** "Legenda" e "Falantes".
  - **Falantes:** cada voz que o detector achou no Short, com **▶ ouvir** uma amostra da voz, a escolha da pessoa (do cadastro ou "+ nova pessoa...") e o botão de cor.
  - **Legenda:** coluna nova "Quem fala" e a escolha **"Quem fala nesta linha"**, para corrigir quando o detector erra. A caixa da linha fica na cor da pessoa (prévia da cor).
  - **Aviso de contraste:** cor escura demais (ex.: azul-escuro) mostra "difícil de ler com a borda preta".
  - O **Desfazer** agora vale para tudo do Short (texto, censura, falantes e edição).
- **Mostrar nome de quem fala** (opcional, por Short, desligado por padrão): uma etiqueta pequena com o nome, na cor da pessoa, acima da legenda, só quando quem fala não é a pessoa padrão. Entra e sai com um fade curto.
- As vozes são ligadas **Short por Short** (arquivo `falantes.json` do projeto), porque o detector de vozes roda em cada corte separado e não reconhece a mesma voz entre Shorts.
- A abertura (cold open), quando fica fora do corte, ganha vozes próprias ("Voz 1 (abertura)"), sem se misturar com as do corte.
- Saiu do `config.json` a opção `cores_falantes` (a ordem de cores). As cores agora vêm do cadastro de pessoas. `cor_por_falante` continua ligando/desligando o detector de vozes.

### Shorts sem número obrigatório
- O pedido ao Claude agora diz: **gere só os cortes que valem a pena** (chamativos e/ou engraçados). Pode ser 0, 3 ou 15: qualidade acima de quantidade. O resumo das diretrizes continua indo junto. (Na 1.3.0 já não havia número fixo no código; o pedido só não falava de quantidade.)
- Cada corte passa a trazer:
  - `"clima"`: `engracado`, `epico`, `tenso`, `emocionante`, `calmo` ou `caotico` (escolhe a música);
  - `"motivo"`: 1 frase dizendo por que o trecho prende;
  - `"nota"`: de 1 a 10, a força do corte.
- **Editor de legendas:** a lista de Shorts fica ordenada pela nota (os mais fortes em cima, com `[8]` na frente) e o topo mostra nota, clima e "por que prende". O número do arquivo (`01`, `02`...) não muda.
- **Máximo de Shorts por vídeo** (*Menu → Máximo de Shorts por vídeo...*, ou `"maximo_shorts"` no `config.json`). Vazio = sem limite. É só um teto: se o Claude mandar mais, o Studio gera os de nota mais alta e avisa quantos ficaram de fora.
- **0 cortes não é erro:** aparece "Nenhum trecho forte o bastante nesse vídeo" (antes a lista dizia "Tudo postado!").
- **`cortes.json` versão 3**, com migração automática: um arquivo antigo (lista solta ou versão 2) ganha `"versao": 3` e a cópia de segurança `cortes.bak.json` (a primeira cópia nunca é apagada). Os campos antigos não mudam; os novos são opcionais.
- As DIRETRIZES DO CANAL ganharam a regra 8 (quantidade, clima, motivo e nota).

### Música tema conforme o clima
- A pasta de músicas agora tem **uma subpasta por clima**: `engracado\`, `epico\`, `tenso\`, `emocionante\`, `calmo\`, `caotico\` e `geral\` (serve para qualquer clima). Um `LEIA-ME.txt` explica onde pôr cada uma.
- **Migração automática:** as músicas soltas (de antes da 1.4.0) são **copiadas** para `geral\`, sem apagar nada. As duas trilhas que vêm com o programa já estão em `musicas\geral\`.
- No render, cada Short usa uma música da pasta do **clima do corte**. Pasta vazia → usa `geral\`. Nenhuma música → o Short sai **sem música** e a janela avisa.
- **Não repete** a mesma música em Shorts seguidos do mesmo projeto e, se der, usa todas as do clima antes de repetir. O sorteio é sempre o mesmo para o mesmo projeto: renderizar de novo não troca a música.
- O campo `"musica"` do corte (ou do `config.json`) continua valendo para pedir uma música pelo nome; `"nenhuma"` deixa sem música.
- **Mixagem:**
  - **Emenda sem pulo:** música menor que o Short agora repete com **crossfade** de 1,5 s (antes repetia "seca"). Música muito curta (menos de 4 s) só repete.
  - **Ducking mais forte:** a música abaixa bem mais quando alguém fala. Nos testes com voz normal, ela abaixava ~3 dB na 1.3.0 e agora abaixa ~9 dB, voltando sozinha depois da fala. Ajustável no `config.json`: `ducking_limiar` (0.015) e `ducking_forca` (10).
  - Volume baixo por padrão (`volume_musica`), fade-in e fade-out curtos, e a música sobe no final (INSCREVA-SE), como antes.
  - Tudo roda no processador: não precisa de placa de vídeo. Nos testes, a mixagem não aumentou o tempo de render de forma perceptível.
- *Menu*: "Músicas de fundo (por clima)" e o novo "Efeitos sonoros" abrem as pastas.
- O `.gitignore` deixou de ignorar os `.wav` de `musicas\` e `efeitos\`: eles agora vão para o GitHub no Push.

### Efeitos sonoros (SFX) e troca de música
- Pasta nova **`efeitos\`**, por categoria: `risada\`, `impacto\`, `falha\`, `suspense\`, `vitoria\`, `transicao\` (pode criar outras). Começa vazia, com um `LEIA-ME.txt` explicando onde pôr os arquivos. *Menu → Efeitos sonoros* abre a pasta. O Studio **não baixa nada da internet**: só usa o que você colocar (sem direitos autorais / licenciado), para não tomar Content ID.
- O pedido ao Claude manda **só as categorias que têm arquivo**. O Claude pode sugerir, por corte, `"sons": [{"tempo": "00:12:15.4", "categoria": "impacto", "motivo": "tomou o soco"}]`.
- **Regras para o Claude** (no pedido e nas DIRETRIZES, regra 9): efeito só quando combina com o momento, nada de som em todo segundo (sem cara de edição frenética), no máximo ~3 por Short e nunca em cima de uma fala.
- **Troca de música num momento-chave** (ex.: virada épica): `{"tempo": "...", "tipo": "musica", "clima": "epico"}`, no máximo 1 por Short. A música nova entra com crossfade.
- **No render:** o Studio escolhe um arquivo da categoria (sem repetir no mesmo Short, se der), põe no tempo certo (o tempo do vídeo original vira o tempo do Short, contando a abertura) e mistura com a voz e a música, com volume próprio e limitador para não estourar.
- Categoria sem arquivo, tempo inválido ou fora do Short: o efeito é ignorado com aviso, sem erro.
- `config.json`: `maximo_efeitos` (3) e `volume_efeitos` (0.8).

### Editor: aba "Áudio e edição"
Na mesma janela de revisar legendas, uma aba nova para a música e os efeitos de cada Short:
- **Interruptores** "Música ligada" e "Efeitos ligados", para comparar rápido com e sem.
- **Música tema:** nome do arquivo e clima do corte, ▶ Ouvir, 🔄 Trocar... (lista das músicas, começando pelas do clima), 🎲 Sortear outra do clima, 🗑 Excluir (Short sem música), controle de volume e "Tirar a troca de música".
- **Efeitos sonoros:** uma linha por efeito (tempo, categoria, arquivo, volume e motivo do Claude), com ▶ Efeito sozinho, ▶ Trecho com o efeito (prévia de ~5 s com a fala, a música e o efeito, sem renderizar o vídeo), ✏ Tempo, 🔄 Trocar arquivo, 🔊 Volume, 🗑 Excluir e "+ Adicionar efeito" (no tempo da linha selecionada na aba Legenda).
- **Avisos:** efeito em cima de uma fala fica em vermelho ("pode cobrir a voz"), e aparece um aviso se passar do máximo de efeitos.
- **Restaurar sugestão do Claude** volta a música e os efeitos ao que o Claude sugeriu (dá para desfazer).
- Salvar, Desfazer e "Renderizar de novo só este Short" valem para tudo. O que você muda vai para `edicao_shorts\NN_edicao.json`; a sugestão do Claude fica guardada à parte. Se a edição ficar igual à sugestão, nenhum arquivo de edição é guardado.
- Shorts gerados antes da 1.4.0: a sugestão é montada na hora em que você abre o Short, do mesmo jeito que o render faria.
- A janela ficou um pouco mais alta (1180 × 780).

### Edição por Short (base para música e efeitos)
- Pasta nova no projeto, `edicao_shorts\`: `NN_sugestao.json` (o que saiu da geração, sugestão do Claude) e `NN_edicao.json` (o que você mudou no editor). Fica separada do `edicao.json` do vídeo longo.
- Se você pedir cortes novos e o Short 03 virar outro trecho, a edição antiga é ignorada em vez de ir para o lugar errado.

### Instalador e documentação
- `build/montar_app.ps1` agora copia `musicas\` **com as subpastas** e a pasta nova `efeitos\` para o app instalado, cria todas as subpastas de clima e de categoria e para com erro se as músicas não forem copiadas. O teste de módulos do build também abre `biblioteca`, `audio_short` e o editor.
- Instalador: na atualização, as músicas e os efeitos **que vêm com o programa** são trocados inteiros (a pasta antiga, sem subpastas, não fica misturada). As suas músicas e efeitos, em `%LOCALAPPDATA%`, não são mexidos.
- `docs/COMO USAR.md`: como cadastrar pessoas e cores, as abas Falantes e Áudio e edição, como organizar as pastas de músicas por clima e de efeitos, e os ajustes novos do `config.json`.
- `README.md`: o mapa "quero mudar X → abra o arquivo Y" com os arquivos novos.
- `docs/DIAGNOSTICO-1.4.0.md` (Fase 0) e `docs/TESTES-1.4.0.md` (tabela de resultados).

### Testes
- **83 testes passando** (tabela completa em `docs/TESTES-1.4.0.md`).
- `testes/test_1_4_0.py`: pessoas e cores, contraste, legenda com nome, migração do `cortes.json`, 0 cortes, teto de Shorts, música por clima (com pasta vazia e sem nenhuma música), não repetir música, limite de efeitos, tempo do efeito no Short, edição por Short (salvar, desfazer, restaurar).
- `testes/test_ponta_a_ponta_audio.py` (novo, roda no Windows e no Linux): vídeo de amostra de 20 s e sons de teste gerados com o ffmpeg. Gera o Short, nomeia um falante, troca a música, adiciona e exclui um efeito e renderiza de novo só este Short. Mede no áudio o ducking, o efeito no tempo certo e se estoura, e confere a cor da legenda no vídeo.
- O teste das telas agora também aperta os botões dos painéis Falantes e Áudio e edição e da janela Pessoas e cores.
- **Erros achados e corrigidos pelos testes:**
  - a música curta parava no meio do Short (o crossfade precisava abrir o arquivo uma vez por repetição);
  - o nome de quem fala ficava em cima da legenda quando ela quebrava em duas linhas.

## [1.3.0] - 2026-11-14

Versão grande: a janela ganhou **duas abas** (Shorts e Vídeos longos / Lives), um **editor de legendas** com censura, o botão **Limpar projeto** e o **aviso de atualização automático**. O código foi reorganizado para ficar fácil de achar as coisas, vários erros escondidos foram consertados e agora existem **testes automáticos**.

> **Ao atualizar:** as suas configurações (vocabulário, correções, marcação da câmera) e músicas saem da pasta de trabalho e passam a ficar junto do programa. O Studio copia sozinho na primeira abertura; não precisa fazer nada.

### Duas abas: Shorts e Vídeos longos / Lives
- A janela principal agora tem **duas abas**, cada uma com a sua lista de projetos e os seus passos:
  - **Shorts:** 1 Transcrever → 2 Pedir cortes ao Claude → 3 Gerar Shorts → 4 Revisar legendas → 5 Publicar, mais "Marcar câmera e gameplay".
  - **Vídeos longos / Lives:** 1 Juntar vídeos (partes da live) → 2 Transcrever a live → 3 Editar vídeo longo, mais "Colar edicao.json". O antigo passo 5 virou o passo 3 desta aba.
- Cada aba mostra só as colunas que interessam: a de Shorts mostra cortes, Shorts e postados; a de Vídeos longos mostra a edição do Claude e o episódio.
- O que vale para o programa inteiro saiu das abas e foi para o botão **Menu**, no topo: novidades, procurar atualização, pasta de trabalho, configurações, vocabulário, correções, músicas, diretrizes, guia e placa NVIDIA.

### Editor de legendas (passo 4 da aba Shorts)
Fluxo novo: gerar o Short → **revisar as legendas** → renderizar a versão final.
- Botão novo **"4 Revisar legendas"**. Abre a lista de Shorts do projeto e, ao escolher um, a legenda em linhas, com início, fim e texto.
- **Editar:** selecione a linha, mude o texto na caixa de baixo e aperte Enter.
  - Com a mesma quantidade de palavras, cada palavra mantém o seu tempo.
  - Com quantidade diferente, o tempo da linha é repartido entre as palavras novas.
- **Amarelo:** palavras que o Claude marcou como incertas (`[[ ]]`). **Sublinhado:** possível erro de português (corretor ortográfico em português; os nomes do vocabulário do canal não contam como erro).
- **Ouvir trecho:** corta do vídeo original só o trecho daquela linha e abre no player. Duplo clique na linha faz o mesmo.
- **Salvar**, **Desfazer** (volta uma mudança por vez) e **Voltar ao original**.
- **Renderizar de novo só este Short:** refaz apenas aquele Short com a legenda revisada, sem refazer a transcrição nem chamar o Claude.
- A legenda original nunca é perdida. Ficam na pasta do projeto: `legendas\NN_original.json` (como saiu da geração) e `legendas\NN_editada.json` (a sua revisão).
- Shorts gerados antes desta versão não têm a legenda guardada: é só renderizar de novo uma vez.
- **Correções viram sugestão:** ao salvar, o Studio mostra as palavras que você trocou à mão e pergunta se quer gravar no `correcoes.txt`, para o erro não se repetir. Só grava se você disser SIM.

### Censura (por Short, desligada por padrão)
As diretrizes do canal permitem palavrão, então nada é censurado sozinho. A censura é uma escolha sua em cada Short.
- **Censurar palavra:** no editor, clique na palavra e no botão. Ela vira `p***` na legenda, só naquele Short.
- **Lista de censura** (`censura.txt`, uma palavra ou expressão por linha): vale só nos Shorts em que você marcar "Censurar as palavras da lista".
- **Adicionar sempre à lista:** grava a palavra selecionada no `censura.txt`.
- **Áudio (opcional):** `"censura_audio"` no `config.json`. O padrão é `"nenhum"` (só a legenda muda). Com `"silencio"`, a palavra é calada; com `"bip"`, entra um bip no lugar.

### Aviso de atualização automático
- Ao abrir, o Studio procura sozinho, **em segundo plano** (a tela não trava), se existe versão nova no GitHub.
- Se tiver, aparece uma janela com o número da versão, as novidades e os botões **"Atualizar agora"** (baixa o instalador, abre e fecha o Studio para instalar) e **"Depois"**.
- Sem internet, ou se o GitHub não responder, não aparece nada: só fica registrado no log.
- **Importante:** com o repositório **privado**, o GitHub não deixa o app consultar as versões, e o aviso não aparece. Ele passa a funcionar quando o repositório for **público**.
- **Modo desenvolvedor** (pasta do GitHub): em vez do instalador, o Studio confere se a `main` do GitHub tem código novo, feito em outro PC, e oferece baixar (Pull). Também avisa quando há alterações suas que ainda não foram para o GitHub (sem Commit ou sem Push).
- Opção no Menu: **"Verificar atualizações ao abrir"** (ligada por padrão; vale só para o PC onde for mudada).
- O botão **Menu → Procurar atualização** usa a mesma consulta e sempre responde.

### Editar o código de qualquer PC (de mesa ou notebook)
- O **`Studio (modo desenvolvedor).bat`** agora prepara tudo sozinho, em qualquer PC:
  1. confere se o Python 3.12 existe (se não, explica o que fazer e abre a página de download);
  2. cria a pasta `.venv` e instala as bibliotecas, **só quando o `requirements` muda** (nas outras vezes abre em poucos segundos);
  3. baixa o ffmpeg para a pasta `bin`, o mesmo do instalador;
  4. com placa NVIDIA, baixa as bibliotecas dela; sem placa (notebook), tudo funciona no processador;
  5. abre o Studio.
- **Sincronização segura:** no modo desenvolvedor, **antes de abrir** a janela o Studio confere o GitHub:
  - tem código novo, feito em outro PC? Pergunta se quer baixar e já abre com ele;
  - tem alterações suas que ainda não foram para o GitHub? Avisa para fazer Commit e Push.
- O `README.md` ganhou a seção **"Configurar em outro PC"**, passo a passo, com a regra de ouro: antes de mexer, Fetch/Pull; depois de mexer, Commit + Push.
- Nada no código depende de um PC específico: não há caminhos fixos como `F:\...`. A pasta de trabalho é escolhida em cada PC.

### Testes automáticos
- Pasta nova **`testes/`**, com `pytest`:
  - **testes rápidos** (menos de 1 segundo): tempos, versões, pastas, correções, censura, `cortes.json` v2, duração do Short, legendas editadas, edição do vídeo longo, capítulos e limpeza;
  - **de ponta a ponta**: um vídeo de amostra de 20 s, com a voz do Windows falando, passa por transcrever → cortes → Short → editar a legenda → renderizar de novo, no processador (como no notebook);
  - **botão a botão**: aperta cada botão das duas abas, das janelas e do Menu, e falha se algum der erro.
- Nenhum teste usa os seus vídeos ou a sua pasta de trabalho. A tabela de resultados está em `docs\TESTES-1.3.0.md`.
- As últimas funções grandes (montar a legenda, montar o comando do ffmpeg e transcrever) foram divididas em partes menores, protegidas pelos testes.

### Limpar projeto
- Botão novo **"Limpar projeto (depois de postar)"**, nas duas abas.
- Manda para a **Lixeira do Windows** o que pesa: os Shorts, o episódio, as versões antigas e os temporários. Dá para restaurar pela Lixeira.
- **Guarda o resumo** (poucos KB): cortes, edição, transcrição, legendas revisadas, textos para postar e o que já foi marcado como postado. O projeto continua na lista como "Projeto limpo".
- Avisa antes se algum Short ainda não está marcado como postado ou se existe um episódio gerado.
- Também dá para mandar o projeto inteiro para a Lixeira, inclusive o resumo.
- O vídeo original nunca é tocado.

### Código reorganizado
- A pasta `app\` agora é dividida por assunto:
  - `interface\`: tudo que é tela;
  - `shorts\`: como os Shorts são montados;
  - `videos_longos\`: episódio editado e juntar vídeos;
  - `nucleo\`: a base usada por todos (pastas, ffmpeg, Whisper, transcrição).
- O arquivo da janela principal, que tinha 960 linhas e 4 janelas, virou 6 arquivos menores, um por janela.
- O gerador de Shorts virou 4 arquivos: legendas, montagem, textos e o "maestro".
- As funções grandes dos Shorts e do episódio foram quebradas em funções menores, com nomes que dizem o que fazem.
- O programa agora abre pelo `main.py`. O atalho é trocado sozinho ao instalar a versão nova.
- O `README.md` ganhou um mapa: "quero mudar X → abra o arquivo Y".
- Código padronizado com `black` (formatação) e `ruff` (aponta erros), configurados no `pyproject.toml`.
- Os Shorts não mudaram: o mesmo Short do Bully 11 sai com a imagem idêntica à de antes.

### Configurações fora da pasta de trabalho
- A **pasta de trabalho agora é descartável**: tem só os vídeos e os projetos em produção. Depois de postar, pode limpar.
- **Configurações e músicas ficam junto do programa, no GitHub** (`app\padrao\` e `musicas\`): vocabulário, correções, marcação de câmera e `config.json`. Mudou num PC, fez Commit + Push, chegou no outro.
- No **app instalado**, o que for mudado pelo app fica em `%LOCALAPPDATA%\FamosoZora Studio\configuracoes` (e `\musicas`) e vale **junto** com o que vem do GitHub. As configurações que estavam na pasta de trabalho são aproveitadas sozinhas na primeira abertura.

### Consertos
- **`cortes.json` com erro agora avisa.** Antes, um arquivo quebrado virava "0 cortes" sem mensagem nenhuma. Agora a lista mostra o problema e o gerador para com uma mensagem clara.
- **Placa NVIDIA de volta.** O instalador passava a levar sempre o ffmpeg mais novo do dia, que deixou de aceitar drivers NVIDIA um pouco mais antigos, e o app caía para o processador sem avisar. Agora o ffmpeg é travado na versão 8.1, que funciona com esses drivers, e o app **avisa** quando acha a placa mas não consegue usá-la.
- **Legenda temporária com nome por Short:** gerar dois Shorts do mesmo projeto ao mesmo tempo não mistura mais as legendas.
- **Versões das bibliotecas travadas** (`requirements.txt`). Antes, cada instalador pegava a versão mais nova do dia, e uma atualização de fora podia quebrar o app.
- **Marcar câmera** não salva mais imagens dentro da pasta do programa (elas podiam ir para o GitHub sem querer). Agora vão para `%LOCALAPPDATA%\FamosoZora Studio\marcar_camera`.
- **Arquivos `.json` à prova de queda:** se o PC desligar no meio da gravação, o arquivo antigo continua inteiro (vale para os "Postado", o `edicao.json` e o `config.json`).
- **Arquivo de log:** os erros agora ficam registrados em `%LOCALAPPDATA%\FamosoZora Studio\logs\studio.log`.
- **Transcrever** avisa quando já existe um projeto com o mesmo nome feito de outro vídeo, em vez de substituir calado.
- O download dos modelos de voz não trava mais para sempre com internet ruim (limite de 60 s).
- **Conexão com o GitHub mais confiável:** o Python às vezes recusava o certificado do GitHub ("certificate verify failed"), dependendo do servidor. Agora os downloads do app conferem o certificado do mesmo jeito que o Windows (biblioteca `truststore`).
- Mensagens que citavam botões que não existem mais foram corrigidas.
- O `.gitignore` agora cobre logs, caches, imagens geradas e arquivos de senha.
- O relatório `docs\DIAGNOSTICO-1.3.0.md` lista tudo o que foi encontrado. Ele fica só no GitHub, não vai no instalador.

## [1.2.0] - 2026-11-12

Novidade grande: o Studio agora também edita o **vídeo longo**. A live bruta vira um episódio editado, estilo programa de TV, pronto pra postar toda semana.

### Passo 5: Editar vídeo longo
- Botão novo **"5 Editar vídeo longo"** e coluna nova **Episódio** na lista (`-` = não editado, `revisar` = o Claude já mandou a edição, `ok` = episódio gerado).
- **Pedido de edição pro Claude** (no mesmo estilo do "Pedir cortes"): vai com a pasta do projeto, o resumo das diretrizes e os critérios de corte. O Claude lê o `transcricao_para_claude.txt` direto da pasta (a transcrição não vai colada no pedido) e salva o `edicao.json`.
  - **Sai:** espera antes do jogo, intro, menus e carregamentos longos, pausas e papo com o jogo parado.
  - **Fica:** tudo em que você está jogando, inclusive conversa e piada durante o jogo. Das tentativas repetidas da mesma missão, ficam a primeira, a que deu certo e as que tiveram reação boa.
  - Nenhum corte menor que 30 s, todo corte em fim de frase, e "trecho sem fala não é trecho morto".
- Botão **"Colar edicao.json"**: quando a conversa com o Claude não tem acesso ao PC, copie o JSON que ele mandar e clique aqui. O Studio lê da área de transferência, confere e salva (o anterior vira `edicao_anterior.json`).
- **Janela de revisão** (obrigatória, porque o Claude só vê a transcrição, não a tela):
  - no topo, a duração original → a duração final;
  - a lista do que vai **sair**, com início, fim, duração e motivo;
  - uma caixinha em cada corte para desmarcar (o trecho desmarcado fica no episódio);
  - aviso nos cortes com menos de 30 s;
  - **Ouvir emenda**: gera em segundos um clipe de 10 s (5 s antes do corte + 5 s depois, já emendados) e abre no player;
  - **Gerar prévia (10 min)**: renderiza só os primeiros 10 minutos e mostra a velocidade e a estimativa de tempo do episódio inteiro;
  - **Gerar episódio**.
- O resultado vai para `<pasta do projeto>\episodio\`:
  - o `.mp4` do episódio (com o título do episódio no nome);
  - o `textos_episodio.txt`, com título, descrição e capítulos em português e em inglês, as 3 opções de título, a ideia da miniatura e as tags.
  - Os temporários ficam em `episodio\_temp` e são apagados no fim. Ao gerar de novo, o episódio anterior vai para `episodio\antigos\<data>`.

### Como o episódio é montado
- **Emendas limpas**: cada trecho que fica é recodificado com corte exato, quadro a quadro. O áudio de cada ponta ganha um fade de 15 ms, que tira o estalo. Depois tudo é juntado sem recodificar de novo, e o áudio vira AAC uma vez só, no final. Corte seco (hard cut), sem transição chamativa.
- **Bordas no silêncio**: o começo e o fim de cada corte vão sozinhos para o meio da pausa entre palavras mais próxima (até 2 s), usando o tempo de cada palavra da transcrição.
- **Abertura**: o melhor momento (15 a 30 s) passa antes do episódio, com um fade curto para preto.
- **Capítulos**: o Claude informa os tempos do vídeo original e o Studio converte para o tempo do episódio editado (soma a abertura e os trechos que ficaram). As regras do YouTube são aplicadas sozinhas: o primeiro capítulo é sempre 0:00, cada um tem 10 s ou mais, e o Studio avisa se ficarem menos de 3. Os capítulos também vão gravados dentro do `.mp4`.
- Sai em 16:9, no enquadramento e na resolução originais da gravação (o mesmo fps também).
- **Velocidade**: usa a placa NVIDIA (NVENC) se ela funcionar e, se não, o processador (x264, `veryfast`). O progresso aparece na janela preta, com o tempo que falta.

### Configurações novas (`config.json`)
Entram como padrão. O `config.json` da pasta de trabalho não é reescrito, e a câmera marcada continua igual.
- `episodio_preset`: velocidade do x264 (`veryfast`).
- `episodio_crf`: qualidade (`20`).
- `episodio_ajuste_silencio`: até quantos segundos a borda do corte pode andar até a pausa (`2.0`; `0` desliga).
- `episodio_usar_abertura` (`true`) e `episodio_fade_preto` (`0.35` s).

### Outras mudanças
- `edicao.json` (versão 1): os cortes desmarcados na revisão ficam salvos com `"ativo": false`. Cortes sobrepostos são juntados, tempos fora do vídeo dão erro claro e um JSON com erro de formatação dá uma mensagem amigável (com linha e coluna).
- Módulos novos: `app\editar_episodio.py` (renderização) e `app\pedido_edicao.py` (pedido, validação, silêncio e capítulos). O teste do instalador agora também abre esses dois módulos.
- Os Shorts não mudaram: `gerar_shorts.py` e `transcrever.py` não foram alterados.

## [1.1.0] - 2026-11-12

Organização: o programa e os seus arquivos agora ficam **separados**.

### Pastas
- **Pasta de trabalho** (vídeos, Shorts e configurações) é uma só, tanto no app instalado quanto no modo desenvolvedor. Ela é escolhida na primeira vez que o Studio abre:
  - **SIM** = `Documentos\FamosoZora`;
  - **NÃO** = escolher outra pasta, por exemplo `F:\CLAUDE\canal famosozora`.
- O código no GitHub foi reorganizado:
  - `app\`: código do Studio;
  - `app\padrao\`: configurações iniciais;
  - `musicas\`;
  - `docs\`: guia e diretrizes do canal;
  - `build\`: monta o instalador.
- A pasta do GitHub não guarda mais vídeos nem Shorts. No PC ela passa a ser `F:\CLAUDE\famosozora-studio`.
- "Mudar pasta de trabalho" agora também funciona no modo desenvolvedor.

### Removido (não era mais usado)
- `FamosoZora Studio.bat`, `0 - Instalar (so na primeira vez).bat`, `1 - Transcrever video.bat`, `2 - Gerar Shorts.bat`, `3 - Marcar camera e gameplay.bat`, `Juntar Videos.bat` e `LEIA-ME.txt`. O app instalado e o Studio fazem tudo isso.
- No lugar deles, um único **`Studio (modo desenvolvedor).bat`** na pasta do GitHub, só para testar mudanças antes do instalador.

### Melhorias
- **Juntar vídeos** abre direto na pasta `videos` da pasta de trabalho.
- O GitHub monta o instalador a cada Push (pula quando a versão já foi publicada), então mudar as pastas não exige mais editar o arquivo do GitHub.
- O aviso "Node.js 20 is deprecated" do GitHub foi corrigido (`checkout@v5`, `setup-python@v6`).
- Correção na montagem do instalador: o pip não é mais apagado sem querer (era o erro da primeira tentativa da 1.0.0).

## [1.0.0] - 2026-11-11

O FamosoZora Studio agora é um **app de verdade**, que roda em qualquer PC com Windows 10 ou 11 (64 bits).

### App instalável
- Instalador `FamosoZora-Studio-Setup-1.0.0.exe`: não precisa de administrador, Python, ffmpeg nem `.bat`, porque já vem tudo junto.
- O app fica em `%LOCALAPPDATA%\Programs\FamosoZora Studio`, com atalho na Área de Trabalho e no Menu Iniciar.
- **Pasta de trabalho**: seus vídeos, transcrições e Shorts ficam numa pasta à sua escolha (padrão: `Documentos\FamosoZora`). Para trocar: *Mais opções → Mudar pasta de trabalho*. Atualizar ou desinstalar o app não apaga essa pasta.
- As configurações (`config.json`, `vocabulario.txt`, `correcoes.txt`) ficam em `configuracoes\`, dentro da pasta de trabalho. Se você usar a pasta antiga (`canal famosozora`), elas são aproveitadas automaticamente.
- **Placa NVIDIA opcional**: se o app achar uma placa NVIDIA, ele pergunta se você quer ativar a aceleração (baixa cerca de 1 GB, uma vez só). Também dá para fazer depois em *Mais opções → Ativar placa de vídeo NVIDIA*. Sem NVIDIA, tudo funciona no processador.
- A versão aparece no título e no canto da janela. O botão **"Novidades da versão"** mostra estas notas, e elas abrem sozinhas depois de cada atualização.
- **"Procurar atualização"** abre a página de versões no GitHub. Para atualizar, é só instalar a versão nova por cima.
- Ícone novo.
- Botões menos usados foram para o menu **"Mais opções ▾"**: músicas, configurações, vocabulário, correções, diretrizes, guia, pasta de trabalho e GPU.

### Build automática no GitHub
- Quando o número em `versao.py` muda e vai para o GitHub (Push), o GitHub monta o instalador e publica em *Releases*, com o texto desta página.
- Quem ainda usa a pasta clonada pelo GitHub Desktop continua funcionando como antes.

### Shorts: visual
- **Removido o título amarelo** (a caixa amarela do gancho no começo do Short). Ele pode voltar com `"mostrar_texto_gancho": true`, mas agora como texto branco limpo, sem caixa.
- **Transição suave do gancho**: a abertura (cold open) se mistura no corte com um *fade* de 0,45 s, no vídeo e no áudio, no lugar do flash branco. Dá para ajustar com `"transicao"` (ex.: `"fade"`, `"fadeblack"`, `"smoothleft"`, `"nenhuma"`) e `"duracao_transicao"`.
- **Legendas novas**:
  - sem o amarelo;
  - **letra maior** (96, era 84) e **borda mais fina** (4, era 7);
  - a palavra falada fica cheia e um pouco maior, e as outras ficam levemente apagadas.
- **Cor por pessoa que fala**: o app identifica as vozes de cada corte. Quem fala mais fica em branco e as outras pessoas ganham outras cores (ciano, rosa, verde, laranja).
  - A legenda troca de linha quando muda quem fala.
  - Dá para ajustar com `"cor_por_falante"`, `"cores_falantes"` e `"sensibilidade_falantes"`. Valor maior junta mais as vozes; valor menor separa mais.
  - Usa modelos pequenos (cerca de 45 MB, baixados uma vez) e roda no processador. Os resultados ficam guardados em `falantes_cache.json`.

### Claude e as diretrizes do canal
- Arquivo novo, **`DIRETRIZES DO CANAL.md`**, com o Memo nº 01:
  - YouTube como TV;
  - Short apresenta, vídeo longo aprofunda;
  - título honesto;
  - foco nas partes jogando;
  - séries com roteiro;
  - conteúdo global.
- O botão **"2 Pedir cortes ao Claude"** agora manda essas regras junto com o pedido:
  - só momentos jogando;
  - cortes que se entendem sozinhos;
  - título honesto;
  - pouca hashtag;
  - palavrão pode ficar.
- Título e descrição em **inglês** (`youtube_titulo_en`, `youtube_descricao_en`). Aparecem em `textos_para_postar.txt` e nos botões **"Título EN"** e **"Desc. EN"** da janela Publicar.

## [0.4.0] - 2026-11-11

### No GitHub
- O programa foi para um repositório privado no GitHub, publicado pelo GitHub Desktop.
- Novo `.gitignore`: só o programa vai para o GitHub. Vídeos, transcrições e Shorts ficam no computador.
- Botão **"Baixar atualização (GitHub)"** no Studio.
- `README.md` e a seção "Usar em outro computador" no guia.

## [0.3.0] - 2026-11-10

### FamosoZora Studio (painel único)
- Painel com os 4 passos: **Transcrever → Pedir cortes ao Claude → Gerar Shorts → Publicar**.
- Janela **Publicar**: copia título, descrição e tags do YouTube e as legendas do TikTok e do Instagram e marca "Postado" em cada rede.
- `cortes.json` versão 2:
  - abertura (cold open);
  - texto do gancho;
  - legenda corrigida pelo Claude (`[[ ]]` marca o que é incerto);
  - textos por rede.
- Legenda de alta precisão: com GPU, retranscreve cada corte com o Whisper large-v3 e alinha com a legenda do Claude.
- Final de 3,5 s borrado, com "VÍDEO COMPLETO NO CANAL / INSCREVA-SE / youtube.com/famosozora".
- Músicas de fundo "idle" próprias, que abaixam sozinhas quando alguém fala (*ducking*).
- Layout padronizado: câmera de 1080×600 em cima e jogo de 1080×1320 embaixo. A câmera é marcada uma vez em *Marcar câmera e gameplay*.
- Vocabulário (nomes do canal) e correções automáticas da transcrição.
- Ao refazer os Shorts, os antigos vão para `prontos\antigos\<data>`.

## [0.1.0] - 2026-11-10

### Primeira versão
- Transcrição com Whisper (`1 - Transcrever video.bat`): gera o `.srt` do vídeo completo e a transcrição para o Claude.
- Geração de Shorts a partir dos cortes escolhidos pelo Claude (`2 - Gerar Shorts.bat`), com legenda palavra por palavra.
- **Juntar Vídeos**: junta as partes de uma live num vídeo só.
- Instalador por `.bat`: ffmpeg, Python 3.12, Whisper e GPU NVIDIA.
