# Gravar no OBS para o Studio entender melhor a live

Este guia mostra como gravar a live de um jeito que ajuda o Studio a achar os bons momentos:

1. o **microfone numa faixa separada** (o Studio ouve a sua risada e o seu grito sem o barulho do jogo por cima);
2. um **atalho de marcador** (você aperta quando acontecer algo bom);
3. um **teste de 1 minuto** para ver se deu certo.

Faça com calma, **num dia sem live**. Precisa do OBS 30.2 ou mais novo (o número aparece em **Ajuda > Sobre**). Os
nomes abaixo são os do OBS em português; em versões diferentes um ou outro nome pode mudar um pouco.

## Antes de mexer

- Abra **Arquivo > Configurações** e tire uma foto (ou anote) das abas **Saída** e **Áudio**, do jeito que estão hoje.
  Se algo der errado, é só voltar.
- Faixa de áudio é uma "trilha" de som dentro do mesmo arquivo de vídeo. **Na live, quem está assistindo continua
  ouvindo tudo junto** (a faixa 1). As outras faixas só existem na gravação.
- Use **fone de ouvido**. Com o som do jogo saindo na caixa de som, o microfone grava o jogo junto e a faixa separada
  deixa de servir.

## 1. O microfone numa faixa separada

A ideia é esta:

| Faixa | O que vai nela |
|---|---|
| 1 | **Tudo** (é a da live e a do vídeo pronto) |
| 2 | **Só o seu microfone** |
| 3 (se quiser) | O jogo, junto com o Discord |

### 1.1 Modo de saída "Avançado"

Em **Configurações > Saída**, no alto, em **Modo de saída**, escolha **Avançado**.

**Atenção:** se antes estava em **Simples**, o modo Avançado tem os próprios ajustes de transmissão. Na aba
**Transmissão**, confira se o **Codificador de vídeo** e a **Taxa de bits do vídeo** ficaram iguais aos de antes (os
que você anotou), e deixe a **Faixa de áudio** da transmissão em **1**. Se você já usava o Avançado, não mude nada na
aba Transmissão.

### 1.2 Aba "Gravação"

- **Tipo:** Padrão.
- **Caminho de gravação:** a pasta onde você quer os vídeos.
- **Formato de gravação:** **MP4 híbrido (.mp4)**. Ele aceita várias faixas de áudio, aceita os marcadores e não
  perde a gravação inteira se o PC desligar no meio.
- **Faixa de áudio:** marque **1** e **2** (e **3**, se for usar). Sem marcar aqui, a faixa não é gravada.
- **Codificador de vídeo:** se o PC é fraco, deixe **(Usar o codificador da transmissão)**: a gravação não pesa mais
  nada. Se você já grava com outro codificador e está tudo bem, deixe como está.

Clique em **Aplicar**.

### 1.3 Dizer o que vai em cada faixa

Menu **Editar > Propriedades de áudio avançadas**. Cada linha é uma fonte de som, e à direita ficam os quadradinhos das
**Faixas** (1 a 6). Deixe assim:

| Fonte | Faixa 1 | Faixa 2 | Faixa 3 |
|---|---|---|---|
| Microfone (Mic/Aux) | marcada | **marcada** | desmarcada |
| Áudio do desktop (jogo) | marcada | desmarcada | marcada |
| Discord, se for uma fonte separada | marcada | desmarcada | marcada |
| Música, alertas e todo o resto | marcada | desmarcada | como quiser |

Três coisas importantes:

- **A faixa 1 fica marcada em TODAS as fontes.** Se desmarcar, aquele som some da live.
- **A faixa 2 fica marcada SÓ no microfone.** As fontes novas já nascem com todas as faixas marcadas: se um dia você
  criar um alerta ou uma música, volte aqui e desmarque a 2.
- **Não deixe o Discord sozinho numa faixa** (só as vozes dos amigos). O Studio procura **uma** faixa que tenha só voz;
  com duas, ele não sabe qual é a sua e usa a mistura. Junte o Discord com o jogo na faixa 3, ou deixe só na faixa 1.

### O que o Studio faz com isso

Ele escuta 12 pedacinhos espalhados pela gravação e só usa a faixa do microfone quando tem certeza: a faixa tem voz e
nada de música ou explosão, outra faixa tem o som do jogo, e não há outra faixa só de voz. Sem certeza, ele faz como
sempre fez (usa o som misturado). O vídeo pronto continua saindo com a **faixa 1**.

## 2. O atalho do marcador

1. **Configurações > Teclas de atalho**.
2. Procure **Adicionar marcador de capítulo (apenas em MP4/MOV híbrido)**.
3. Clique no campo ao lado e aperte a tecla que você quer. Escolha uma que **nenhum jogo use** (por exemplo, uma tecla
   que sobra no teclado, ou Ctrl + Shift + uma letra). **Aplicar**.

Na live: aconteceu uma coisa boa (risada, susto, raiva, vitória, um tombo, uma história)? **Aperte o atalho logo
depois.** Não precisa ser na hora: o Studio olha principalmente para os segundos **antes** da marca.

O marcador só funciona **enquanto está gravando**, com o formato MP4 híbrido ou MOV híbrido.

### Sem o atalho: um arquivo de texto

Se você grava em MKV, ou prefere anotar depois, crie um arquivo de texto **com o mesmo nome do vídeo** e final
`.marcas.txt`, na mesma pasta. Exemplo: `2026-12-22 20-00-03.marcas.txt`.

Uma marca por linha, com o tempo **dentro do vídeo**, e se quiser o tipo e um recado:

```
1:02:33
1:15:00;risada
2:40:10;falha;caiu da ponte
```

Tipos que o Studio conhece: risada, raiva, susto, vitória, falha, história. Outra palavra vira um recado normal.

Também dá para anotar **a hora do relógio** (a hora em que aconteceu). Para o Studio saber que é o relógio, escreva
`relogio` na primeira linha. A hora em que a gravação começou vem do nome que o OBS dá ao arquivo
(`2026-12-22 20-00-03`); se você mudou o nome, escreva-a você:

```
inicio: 20:00:03
21:02:36;susto
```

### Cuidado: juntar partes

Se a live ficou em mais de um arquivo e você usar **Juntar partes** no Studio, os marcadores vão junto (ele grava um arquivo
`.marcas.txt` ao lado do vídeo juntado). Mas quando as partes são diferentes entre si (tamanho ou FPS), só a primeira
faixa de áudio sobra. Prefira gravar a live num arquivo só.

## 3. Teste de 1 minuto

1. Abra um jogo com som, coloque o fone e clique em **Iniciar gravação** (não precisa transmitir).
2. Fale bastante durante o minuto. Aperte o atalho do marcador **duas vezes**, com uns 20 segundos entre elas.
3. **Interromper gravação**. Abra a pasta em **Arquivo > Mostrar gravações**.
4. Abra o vídeo no **VLC** (o player do Windows nem sempre deixa trocar de faixa).
5. No menu de **Áudio** do VLC, em **Faixa de áudio**, troque de faixa e ouça:
   - faixa 1: você **e** o jogo;
   - faixa 2: **só você** (se ouvir o jogo baixinho, o som está vazando para o microfone: fone mais fechado, volume
     menor);
   - faixa 3, se usou: o jogo sem a sua voz.
6. No menu de **Reprodução** do VLC, procure **Capítulo**: devem aparecer os dois que você marcou (mais um no começo,
   que o OBS cria sozinho e o Studio ignora).

Se aparecer só uma faixa, volte ao passo 1.2 (os quadradinhos de **Faixa de áudio** da aba Gravação). Se não aparecer
capítulo, confira o **Formato de gravação** e o atalho.
