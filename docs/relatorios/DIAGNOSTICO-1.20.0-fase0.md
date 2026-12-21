# Diagnóstico 1.20.0 · Fase 0: o "Melhores momentos" de uma playlist, medido

Este relatório mostra o que o Studio faz **hoje** quando recebe uma playlist de episódios já publicados e usa
"Juntar partes" + versão "Melhores momentos" (o jeito em que o Crash foi feito). Nada no Studio foi mudado ainda.

## Como foi medido

- **Playlist de amostra** (`testes/amostra_playlist.py`): 3 episódios, cada um com:
  - intro falada ("fala galera, bom dia...") de 20 s;
  - gameplay com 3 picos de 12 s (grito alto + "não acredito, caramba");
  - despedida ("se inscreve, deixa o like...") de 17 s;
  - outro de 8 s com música, em que o Whisper "inventa" um "Obrigado por assistir".
- Cada parte tem **uma cor num canto do vídeo** (vermelho = intro, cinza = gameplay, azul = despedida, verde =
  outro). No fim, o vídeo gerado é olhado a cada 0,5 s e a cor diz de onde veio cada pedaço. Ou seja, a conferência
  é no **arquivo final de verdade**, e não numa conta.
- **Fluxo rodado de ponta a ponta** (`testes/medir_playlist.py`): Juntar partes → analisar → ação da ponte
  `escolher_versao` "melhores" → gerar o episódio (com o outro do canal no fim).
- **Dois casos:**
  - **sem o Claude**: o Studio escolhe pelos sinais (quantidade de fala por minuto). É o que acontece quando o
    Claude Code não está no PC ou falha.
  - **com um "Claude perfeito"**: um Claude simulado que só marca os picos de verdade, do jeito que o pedido de hoje
    manda ("comece um pouco antes, termine depois do desfecho"). É o **melhor caso possível** do fluxo de hoje.
- **O que eu não consegui medir:** o Claude de verdade não roda neste ambiente de testes. Por isso não dá para dizer
  aqui quanto de intro e despedida o Claude real marcou no Crash. O que dá para provar é que **nada no código o
  impede**, e que mesmo o Claude perfeito não escapa da intro do ep. 1.

## Resultado 1 · episódios de 3 min (como o plano pediu), sem o Claude

Vídeo juntado: 9:00. Vídeo final: 6:21 (com o outro do canal).

O vídeo final, pela cor de cada pedaço:

> 00:00 INTRO → 00:14 gameplay → 01:43 DESPEDIDA → 01:56 OUTRO → 02:04 INTRO → 02:18 gameplay → 03:48 DESPEDIDA
> → 04:01 OUTRO → 04:09 INTRO → 04:23 gameplay → 05:52 DESPEDIDA → 06:05 OUTRO

| Parte | Entrou | Existia |
|---|---|---|
| Intro | 39 s (65%) | 60 s |
| Picos (os momentos bons) | 89 s (82%) | 108 s |
| Despedida | 35 s (68%) | 51 s |
| Outro | 16 s do meio + 8 s do canal no fim | 24 s |

Nesse tamanho, **nada é escolhido**: o alvo mínimo de 10 min é maior que a série toda (9 min), então a versão
"Melhores momentos" não corta nada. O que encurtou o vídeo foi o corte de pausas antigo (da 1.8.0), que entra
sozinho quando a versão não tem nenhum corte. Bônus: a ponte respondeu "o episódio fica com uns 9 min", e o vídeo
saiu com 6:21. A conta da ponte não sabe desse corte de pausas.

## Resultado 2 · episódios de 10 min, sem o Claude

Vídeo juntado: 30:00. Alvo: 10 min (o mínimo). Vídeo final: 10:40.

> 00:00 INTRO → 00:20 gameplay → 04:12 OUTRO → 04:14 INTRO → 04:34 gameplay → 07:22 OUTRO → 07:24 INTRO → 07:44
> gameplay → 10:32 OUTRO

- **As 3 intros entraram inteiras (100%)**. A nota é pela quantidade de fala, e intro tem muita fala.
- **Picos: só 78% entraram.** Um pico do ep. 2 e um do ep. 3 ficaram de fora para dar lugar às intros.
- 2 s do outro de cada episódio entram colados à intro seguinte (o minuto da intro é escolhido com 2 s de folga
  antes).
- O resto do vídeo é gameplay comum: os "momentos" são minutos inteiros de 60 s.

## Resultado 3 · episódios de 10 min, com um "Claude perfeito"

Vídeo juntado: 30:00. Vídeo final: 5:02.

> 00:00 INTRO (ep. 1, 20 s) → 00:20 os 9 picos, em ordem → 04:54 OUTRO do canal

- **A intro do ep. 1 abre o vídeo.** A leitura da conversa acha a intro, ela vira "protegida" e é posta antes de
  tudo (`melhores_momentos.escolher`).
- **9 palavras cortadas ao meio** nas bordas dos momentos: a borda "fora dos melhores" vira quadro sem ir para o
  silêncio.
- Sem despedida e sem outro no meio, mas só porque este Claude simulado não marcou nada lá. O pedido de hoje não
  proíbe (ver abaixo).
- Os momentos saem colados, sem cartela, sem música e sem nivelar o volume. A ordem é sempre a do tempo.

## Os defeitos, cada um provado num teste (`testes/test_1_20_0.py`)

| Defeito | Teste |
|---|---|
| A intro do ep. 1 vira "protegida", vai para o começo e o corte automático não pode tirar | `test_defeito_a_intro_do_ep1_e_protegida_e_vai_para_o_comeco` |
| Sem o Claude, as intros de todos os episódios entram inteiras e os picos sobram | `test_defeito_sem_o_claude_entram_as_intros_e_os_outros_de_cada_episodio` |
| O pedido ao Claude não fala de intro, despedida, outro nem episódio, e manda "comece antes / termine depois do desfecho"; um momento inteiro em cima do outro (do "Obrigado por assistir" inventado) é aceito | `test_defeito_o_pedido_nao_proibe_intro_despedida_nem_outro` |
| `JUNTAR_SE_PERTO` (8 s) cola o fim de um episódio no começo do seguinte, com o outro no meio | `test_defeito_juntar_se_perto_cola_dois_episodios` |
| A ordem é sempre a do tempo (o momento de nota 6 abre o vídeo se vier antes) e os títulos não viram capítulos | `test_defeito_ordem_sempre_cronologica_e_sem_capitulos` |
| As bordas dos momentos cortam palavra ao meio | `test_defeito_borda_dos_melhores_corta_palavra_ao_meio` |
| Duração fixa: 9 min de série → "10 min de melhores" (entra tudo); 20 h → no máximo 45 min, tenha o material que tiver | `test_defeito_duracao_alvo_fixa_em_8_por_cento` |
| De ponta a ponta (lento): intros, despedidas e outros de todos os episódios no vídeo final; o outro do canal entra de novo no fim; o Juntar não guarda onde cada episódio começa e a transcrição juntada não marca episódio | `test_ponta_a_ponta_hoje_sem_o_claude` |
| De ponta a ponta (lento): mesmo com o Claude perfeito, a intro abre o vídeo e há palavras cortadas | `test_ponta_a_ponta_hoje_com_um_claude_perfeito` |

Estes testes **passam porque o defeito existe**. Quando uma fase consertar um defeito, o teste dele passa a conferir
o jeito certo. Por exemplo, o da intro vira "a intro NUNCA entra nos melhores momentos" na Fase 2.

## Quanto tempo leva (neste ambiente: processador, sem placa NVIDIA)

| Passo | 3 × 3 min | 3 × 10 min |
|---|---|---|
| Juntar partes | 1 s | 4 s |
| Analisar (versão leve + som/imagem + Claude falso) | 30 s | 115 a 119 s |
| Gerar o episódio | 22 s | 22 a 33 s |

A versão leve do editor (proxy) é ~40% da análise. No PC do canal, com NVENC, ela é bem mais rápida. Numa série
real de dezenas de horas, o tempo grande é a transcrição e o Claude, não o render.

## Para repetir

- Testes rápidos: `python -m pytest testes/test_1_20_0.py`.
- De ponta a ponta (cerca de 3 min): `python -m pytest -m lento testes/test_1_20_0.py -s`.
- Só o relatório, com episódios do tamanho que quiser: `python testes/medir_playlist.py 600 sinais` (ou
  `claude_falso`).
