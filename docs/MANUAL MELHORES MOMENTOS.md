<!-- Manual do editor de melhores momentos de série (1.20.0). Vai dentro dos pedidos ao Claude (seções B3/B4 e B1/B2/B6/B7/B9) e é a fonte dos números do config.json (mm_*). Mude com cuidado: o texto entre as marcas de seção é lido pelo Studio. -->

# Manual dos melhores momentos de série

Grave como `docs/MANUAL MELHORES MOMENTOS.md`. Este texto vai **dentro dos pedidos ao Claude** (Fases 3 e 4) e vira
os números do `config.json`. Legenda: **[E]** veio de editor ou criador reconhecido, **[C]** é consenso de várias
fontes, **[R]** é ponto de partida para calibrar com a retenção do canal.

### B1. Duração: o material manda, não um número fixo
1. **O vídeo dura o que o material bom aguenta.** Não esticar e não espremer. [C]
2. **Ponto de partida:** de 8 a 12% das horas jogadas, ou seja, de 5 a 7 min de destaque por hora de gameplay bruto,
   e pelo menos 60 min quando houver material. Só com momentos de nota alta. [R: até a 1.20.0 eram de 1 a 3 min por
   hora, e o dono achou 44 min pouco para muitas horas de série]
   - Vídeo longo funciona na TV e no nicho. [C: a TV é a tela nº 1 do YouTube nos EUA; em 2024, o tempo assistido em
     vídeos de 30 min ou mais subiu de 65% para 73%. Medido em 12/2026: um canal brasileiro grande do nicho tem
     mediana de 2h10 por vídeo]
   - Referência do nicho:
     - SMzinho: os "Best Moments" oficiais têm de 31 a 34 min e as "Mega compilações", ~1 h;
     - mediana dos vídeos editados de streamers grandes: Jynxzi 37 min, Ludwig 52 min (até quase 2 h), CaseOh 1h40
       [dado de amostra de 12 vídeos por canal, umbrellacreators.com].
   - **Acima de ~2h30 de material bom:** dividir em **Parte 1 / Parte 2** por arco natural (ex.: Eps. 1–10, 11–20).
     [R]
3. **Corte duro:** juntar o dobro de candidatos e descartar ~50%. "Kill your darlings": momento morno não entra só
   para cobrir um episódio nem para chegar na duração. [C]

### B2. Estrutura
0. **Série = um vídeo inteiro (1.29.0, `mm_video_inteiro`).** Vale mais que os itens abaixo: a história anda na ordem em que
   aconteceu, sem cartela, sem selo e sem texto na tela; os momentos são escolhidos porque contam a história, e o ritmo varia de cena
   para cena. As cartelas continuam só na retrospectiva do ano e no Top 10. [pedido do dono]
1. **Nada de intro, logo, vinheta ou "fala galera".** Abrir com **ação em até 3 s**. Mostre, não anuncie. [E: memo
   do MrBeast; C]
2. **Ordem:** um **bloco por episódio**, em ordem de episódio. É uma série e o espectador acompanha a progressão.
   Dentro do bloco, os momentos vão em ordem cronológica.
   - O 1º momento do vídeo é forte (nota 8 ou mais).
   - **Cada bloco abre com um momento forte.** É o "rehook" a cada poucos minutos. De preferência, o primeiro momento
     forte do episódio, na ordem em que aconteceu: mostrar a vitória antes das tentativas estraga a história. [R]
   - Alternar intensidade. Pôr um dos mais fortes a ~60–70% do vídeo e **terminar no pico** (vitória, chefe final,
     piada), sem fade longo. Depois vem o outro padrão, uma vez só. [E: MrBeast/Beast Games; C]
3. **Ritmo vem de informação nova, não da velocidade dos cortes.** Momento leve (não faz a história andar e tem nota
   abaixo de 8): no máximo 1 a cada 4 do bloco; em bloco curto, 1. Piada forte não é momento leve. [E: Mario Joos; a
   conta é R] Corte rápido é coisa de Short. O próprio MrBeast desacelerou em 2024 e o público do Jacksepticeye
   rejeitou um vídeo hipercortado. [E]
4. **Mostrar onde estamos:** cartela curta na troca de episódio + selo pequeno "EP 3" num canto, durante o bloco
   (como o Jynxzi faz com os meses). Capítulos: um por episódio. [E: Joos; referência: Jynxzi]
5. **Fio de história, não uma lista de clipes.** Montagem de "fails" solta está fora de moda; o que prende é saber
   o que está rolando e por que importa. [E: finzar] A cartela de cada episódio diz o **objetivo** dele ("EP 3 · a
   fase da ponte"). Quando possível, o bloco mostra a progressão: tentativa → dificuldade → conquista.
6. **Abertura:** o corpo do vídeo é calmo (0 a 4 cortes secos por minuto nas referências medidas), mas o 1º minuto
   pode ser mais denso, com os 2 ou 3 primeiros momentos fortes do ep. 1 em sequência. O SMzinho abre com ~12 cortes
   no 1º minuto. Isso **não** é trailer nem repetição: são momentos do próprio ep. 1, na ordem.

### B3. O que NUNCA entra (zonas proibidas)
- Introdução do episódio ("fala galera", "bom dia", "hoje a gente vai…") e "alô, estão me ouvindo?".
- Despedida, "se inscreve", "deixa o like", "até o próximo" e o **outro do canal**.
- Espera, loading, menu, lobby, pausa, AFK, configuração e problema técnico.
- Leitura de chat sem reação, papo fora do jogo sem graça, piada interna que precisa de 2 h de contexto.
- Silêncio morto de 2 s ou mais (dentro do momento, encurtar).
- Frases inventadas pelo Whisper.

### B4. O que faz um momento bom
- **A reação vale mais que o lance.** Risada de verdade, grito, susto, raiva, "não acredito", palavrão no calor. [C]
- Tipos: fail absurdo, morte boba, clutch, virada, chefe derrotado, "tentativa, tentativa, vitória", descoberta,
  história engraçada **durante o jogo**.
- Em jogo, um clutch silencioso não aparece na fala. Por isso, olhar também **picos de áudio e eventos do jogo**. [E]
- **Arco completo:** setup → pico → reação. Uma ideia e uma emoção por vez. [E: Beast Games]
  - **Setup:** de 5 a 15 s (no máximo ~20 s). Em ~3 s um espectador novo tem que entender o que está rolando.
  - **Reação:** de 2 a 6 s depois do pico. Cortar a cauda longa de risada. Depois da punchline, ir para a reação
    rápido, mas deixar alguns quadros de pausa. [C]
- **Tentativas repetidas:** a 1ª tentativa entra quase inteira, as do meio viram montagem rápida (~1 s cada, com
  contador "morte nº 7" no canto) e a última entra quase inteira, com a vitória. [umbrellacreators.com; C]
- **Comédia:** "chegue tarde, saia cedo". Cortar tudo entre o setup e a punchline e cortar **~6 quadros (0,25 s)
  depois da punchline** antes da reação, que fica. O corte seco depois de uma piada visual provoca a risada.
  [E: Austen Menges; editores do Seinfeld]
- **Duração de cada momento:** de 12 a 120 s (alvo de 20 a 75 s: o vídeo é longo, então cabe o contexto). Só passa
  disso se o arco pedir (chefe inteiro, uma história), e o Claude tem que justificar. [R]
- Só entra **gameplay ativo** (diretriz do canal).

### B5. Cortes
- **Corte seco é a base**, com J-cut/L-cut de 0,2 a 0,5 s para suavizar o encontro de dois momentos. [C]
- **Nunca no meio de palavra ou frase.** Encaixar na fronteira de palavra ou pausa. Se não houver nenhuma em ±1 s,
  estender o trecho.
- Dentro do momento, tirar só espera de verdade (3 s ou mais sem fala e sem ação). Pausas naturais ficam: vídeo
  longo precisa de respiro, e corte milimétrico cansa. [E: vidIQ]
- **Respiro** de 0,5 a 1 s entre momentos. ~1 s de quase silêncio antes de uma virada de energia. [C]
- Formato de tela igual em todos os clipes. [C]

### B6. Transições: uma família, curta, com propósito
| Onde | Transição | Duração | Som |
|---|---|---|---|
| Dentro do momento | corte seco | — | nenhum |
| Momento → momento | L-cut 0,3 s + corte seco | 0,3 s | whoosh baixo **opcional** (no máximo 1 a cada 30 s) |
| Episódio → episódio | **cartela** "EP 3 · título que não entrega o resultado", sobre o próprio vídeo desfocado | 1,0 a 1,5 s | whoosh ou impacto leve |
| Clímax (opcional) | quebra de ritmo: câmera lenta curta + corte de som, ou flash de 3 a 4 quadros | curto | impacto |

Tetos por vídeo: 1 flash a cada 15 min (em série de **terror**, o perfil libera flash no susto: a compilação de
susto do SMzinho tem de 5 a 8 quadros claros por minuto), nenhum glitch, whip só na troca de episódio. Transição de biblioteca
repetida irrita: **se dá para notar a edição, ela atrapalha.** [C, E]

### B7. Trilha sonora e som
- **Medido nos vídeos de referência:** SMzinho (2 vídeos oficiais), uma reupload do "rage no Crash" e Jynxzi
  "Best of 2024". **Nenhum tem música de fundo contínua.**
  - A transcrição marca [Música] só de 1 a 9 vezes em 10 a 45 min. O Jynxzi usa 9 aparições em 45 min, nas viradas.
  - O piso entre as falas é o som do jogo ou quase silêncio, e não há ducking antes dos gritos.
  - A força vem da **dinâmica**: silêncio → susto/grito. Nível típico: RMS mediano em torno de −25 dB, picos de −10
    a −13 dB.
  - [medição por Web Audio no navegador, 21/12/2026]
- **Por isso a trilha padrão é PONTUAL, não uma cama** (`mm_musica_modo = "pontual"`). Ela entra só:
  1. na **cartela de episódio** e nos primeiros 5 a 10 s do bloco;
  2. nas **montagens de tentativas**, no ritmo da montagem;
  3. no **clímax**, entrando de 2 a 4 s antes do pico e saindo depois da reação;
  4. em **trechos de ação sem fala** de 10 s ou mais (corrida, exploração, chefe sem comentário).
  - Fora disso, o som do jogo e a voz são a trilha. Meta: a música aparece em ~10 a 25% do tempo do vídeo.
  - O modo `"cama"` (música baixa o vídeo todo) existe, mas fica **desligado**.
- **Mesma família de música no vídeo inteiro:** cada série tem a sua paleta no perfil (1 ou 2 climas principais +
  o clímax). [E: finzar]
- Ordem de importância: voz → som do jogo → efeitos → música. Música **instrumental**, nunca com letra. [C]
- **Nível quando a música toca:** de −20 a −25 dB abaixo da voz se houver fala; de −10 a −14 dB nos trechos de ação
  sem fala. A música corta em ~4 quadros quando a fala começa e volta em 20 a 30 quadros. [C; E: Derek Lieu]
- **Nunca achatar a dinâmica:** sem compressão pesada. Nos sustos, o silêncio antes é parte da piada.
- **A música some na piada:** ela cai de 150 a 300 ms antes do pico e volta de 1 a 2 s depois, com fade de ~1 s.
  Também some no "erro", que é o sinal de que deu ruim. [E: Daniel Thrasher, Hayden Hillier-Smith]
- **Uma faixa por clima de bloco** (engracado, caotico, epico, tenso, emocionante, calmo). Só troca quando o clima
  muda, e cada faixa fica pelo menos 25 a 30 s. Crossfade de 2 s no mesmo clima, fade de 1 s + 1 s em clima
  diferente. Num clímax, a faixa nova entra de 2 a 4 s antes do pico. Nunca entra faixa nova em cima de uma frase.
- **Efeitos sonoros:** sutis e realistas, no **quadro exato** do acontecimento, um pouco acima da música e abaixo
  da voz, nunca estourando. Memes: no máximo 1 por vídeo, desligados por padrão. [E: Austen Menges, finzar]
- **Final:** −14 LUFS integrado e true peak −1,5 dBTP. Antes de mixar, cada clipe é nivelado a ±2 LU. Áudio ruim
  derruba mais que imagem ruim. [E: Dan Hinz]
- **StreamBeats:** monetizar sem crédito é permitido (FAQ oficial). Usar a faixa como ela é: sem
  pitch/time-stretch, sem remix e sem mashup. Guardar o registro das faixas usadas.

### B8. Imagem
- **Câmera em destaque na grande reação:** ampliar a facecam de 2 a 4 s no pico (o Studio já conhece a área da
  câmera pelo layout dos Shorts). No máximo 1 vez a cada 3 min. [referência: SMzinho e Jynxzi]
- Zoom de 5 a 10% na reação: no máximo 1 por minuto.
- Texto de impacto grande ("NOCAUTE!"): só em pico real, no máximo 1 a cada 10 min. Desligado por padrão.
- Texto de contexto ("5ª tentativa"): 2 a 3 s, sem cobrir o jogo nem a câmera.
- **Legenda queimada:** os 5 vídeos de referência têm, mas o canal é global e usa a **dublagem automática do
  YouTube**, e legenda em PT queimada atrapalha quem assiste dublado. **Nunca entra** no vídeo longo
  (é só dos Shorts; a opção de ligar saiu na 1.31.1). Sobem as legendas CC em PT e EN (`.srt`).

### B9. Título, thumb, capítulos, descrição
- Título honesto, **no jeito dos títulos do canal** (o Studio manda exemplos no pedido): uma frase do dono sobre algo que acontece no
  vídeo + "MELHORES MOMENTOS" + jogo. Exemplo: `CAÍ DA PONTE DE NOVO | MELHORES MOMENTOS - Crash Bandicoot`, mais o título em inglês.
- Descrição: 1 ou 2 frases curtas do dono. Os capítulos e o texto fixo do canal o Studio põe.
- Capítulos: um por episódio, com nomes que não entregam o resultado ("EP 7 · A ponte", não "EP 7 · morri 12 vezes").
- Thumb: 3 sugestões a partir dos frames de maior reação (rosto grande + jogo).

---
