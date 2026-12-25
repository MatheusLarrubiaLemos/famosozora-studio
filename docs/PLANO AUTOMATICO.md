# GIGA PLANO: o Studio que edita sozinho e aprende

Plano para o **Claude Code**, dentro do repositório `famosozora-studio`. Escrito em 24/12/2026 lendo o código da **1.26.2** (commit `f0972f9`).

---

## 0. Cole isto no Claude Code

```text
Leia inteiro o arquivo "GIGA PLANO - Studio automatico que aprende.md" e execute.

1. Antes de tudo: git pull, leia CLAUDE.md, docs/ARQUITETURA.md, docs/DIRETRIZES DO CANAL.md, docs/PLANO QUALIDADE.md
   e docs/AUTOMACAO.md. Confira se o que o plano diz do código ainda vale; se mudou, vale o código, e você anota a diferença.
2. Crie a branch claude/studio-automatico a partir da main. Copie o plano para docs/PLANO AUTOMATICO.md e vá marcando
   o andamento nele, para outra conversa conseguir continuar.
3. Faça a Fase 0 e a Fase 1 completas, com testes. Depois siga para as próximas, na ordem, sem pular critério de pronto.
4. Não me pergunte o que o plano já decide. Só pare se faltar algo que apenas eu posso fazer (seção 13) ou se for
   impossível seguir sem quebrar uma regra da seção 3. Nesse caso, adiante o resto e me diga o que falta.
5. Nada vai para a main nem vira versão sem eu escrever "pode lançar". Nada é postado sem mim.
6. No fim de cada fase, me diga em português simples: o que já funciona, o que você testou de verdade,
   o que não deu para testar e o que eu preciso fazer.
```

---

## 1. O que o dono quer

> "Eu só quero gravar e postar. Editar é com ele."

1. Ele grava. A gravação cai numa pasta.
2. O Studio faz tudo sozinho: transcreve, escolhe, corta, monta, sonoriza, confere, refaz o que saiu ruim e prepara título, descrição e thumb.
3. Ele abre a tela **Prontos para postar** e posta.
4. Com o tempo, a edição melhora sozinha, estudando os vídeos que ele joga numa pasta e os números do próprio canal.

**O que ele NÃO quer:** escolher estilo, aprovar técnica, marcar preferência, revisar corte nem responder pergunta no meio do caminho.

**O Studio só EDITA.** Não abre, não fecha, não controla e nem procura saber de outro programa (OBS, jogo, navegador). Não grava, não abre sozinho com o Windows e não posta. Ele pega o vídeo pronto da pasta e devolve editado.

**Aprender não é copiar.** O Studio não cria "o estilo do fulano". Ele junta o que vários vídeos ensinam num conhecimento só de edição ("a reação respira antes do corte") e usa isso com o material e a identidade do canal.

### A régua de cada decisão
- Isso tira trabalho do dono ou põe mais? Se põe, está errado.
- O vídeo fica melhor para quem assiste? Se não dá para saber, entra como teste, não como regra.
- Se der errado de madrugada, o que ele encontra de manhã? Deve ser um vídeo bom ou uma frase clara, nunca um vídeo estragado.

---

## 2. Como o Studio está hoje

### 2.1 O que já existe e deve ser REAPROVEITADO

| Preciso de | Já existe em |
|---|---|
| Rodar um passo pesado e emendar no próximo | `interface_web/acoes.py`: `rodar_script(..., depois=)`, `rodar_funcao`, `Tarefa.seguinte` |
| Fila com estado em disco que continua de onde parou | `shorts/lote.py` (bom modelo; só faz Shorts) |
| Trava entre processos | `nucleo/trava.py` |
| Pedir ao Claude com nova tentativa, limite do plano e login vencido | `nucleo/claude_local.py` (`ErroLimite`, `ErroLogin`, `pedir_json`) |
| Não pagar duas vezes pela mesma resposta | `shorts/conversa.py` |
| Analisar a live | `autoedit/analisar.py` |
| Risada, grito, susto, silêncio | `autoedit/eventos.py` (modelo CED-tiny; ele tem classe de música, mas o Studio ainda não gera evento de música: isso é novo) |
| Claude olhando quadros do vídeo | `autoedit/olhar_tela.py` |
| Escolher Shorts com nota, prova, veto e juiz | `shorts/escolha.py`, `avaliar.py`, `juiz.py`, `texto_final.py` |
| Montagem do Short | `shorts/plano_visual.py`, `montagem.py` |
| Episódio costurado | `videos_longos/editar_episodio.py`, `costura.py`, `revisao_episodio.py` |
| Efeitos, com teto e regra dos dois sinais | `nucleo/efeitos_video.py`, `videos_longos/dois_sinais.py` |
| Medir um vídeo pronto (volume, preto, congelado, trocas de imagem, silêncio) | `qualidade/medidas.py` |
| Conferir antes de publicar | `publicacao/conferencia.py`, `medir_video.py` |
| Títulos com prova e thumbs | `publicacao/embalagem.py`, `thumbs.py` |
| Números e retenção do canal em cima dos cortes | `canal/coletar.py`, `retencao.py`, `partes.py`, `aprender.py` |
| Ponto para colar aprendizado no pedido do Claude | `perfil["aprendizado"]` em `momentos_v2.py` e `roteiro_melhores.py`; `_o_que_o_publico_fez()` em `pedido_edicao.py` |
| Antes e depois, com teste cego | `qualidade/comparar.py` |
| Ponte por arquivos para o Claude | `interface_web/automacao.py` |

### 2.2 Onde o Studio para e espera o dono

Este é o trabalho da Fase 1. Cada linha precisa de uma decisão automática.

| # | Onde para hoje | O que o automático faz |
|---|---|---|
| P1 | O dono adiciona a live e clica em transcrever | Vigia a pasta e começa sozinho (5.2) |
| P2 | O dono diz se é Short ou vídeo longo | Gravação longa vira os dois (5.4) |
| P3 | Live em partes: o dono usa "Juntar partes" | Agrupa sozinho quando tem certeza (5.3) |
| P4 | Depois de transcrever: "Pedir os cortes" | `pedir_cortes`, em sequência |
| P5 | Depois dos cortes: "Gerar os Shorts" | `gerar_shorts`, em sequência |
| P6 | "Revisar os Shorts" (legendas) | O corretor automático confere (Fase 2) |
| P7 | "Revisar os cortes e gerar o episódio" | Decide pelas regras da 5.5 e gera |
| P8 | Live separada em episódios: "aprove e gere cada um" | Regra da 5.5 |
| P9 | Série: "assista às duas durações e escolha" (`mm_comparar_duracao`), que trava a publicação | No automático não gera a segunda: usa a duração calculada |
| P10 | Série: revisar o roteiro; o checklist trava | Conserta pelo checklist (Fase 2) e gera |
| P11 | Série já revisada: `serie_analisar` pergunta | Nunca mexe no que o dono revisou |
| P12 | Título e thumb: o dono escolhe entre 5 e entre 3 | Escolhe o melhor e guarda os outros |
| P13 | "Publicar assim mesmo?" na conferência | Conserta antes. Se não der, separa o vídeo com o motivo |
| P14 | Pesos da nota: aceitar ou recusar (`canal_peso`) | Aplica sozinho, com as mesmas travas de hoje |
| P15 | Final do Short: escolher seco ou INSCREVA-SE (`canal_final`) | Fica com o que ganhar o teste |
| P16 | Sons: ouvir e aprovar um por um | **Continua com ele, uma vez só** (seção 13) |
| P17 | Contas em cima dos números do YouTube (`canal_contas`) | **Continua com ele, uma vez só** (seção 13) |
| P18 | Postar | **Continua com ele, sempre** |

### 2.3 Armadilhas confirmadas no código
- **Fechar a janela para as tarefas** (`interface_web/janela.py`, `_ao_fechar`). O automático só anda com o Studio aberto.
- **Não existe nada que vigie pasta.**
- **As tarefas de `acoes.py` rodam juntas, sem fila.** Duas transcrições ao mesmo tempo num processador só travam o PC. O automático precisa da própria fila.
- **`videos_sem_projeto()` olha só a raiz de `videos\`** e não sabe se o arquivo ainda está sendo gravado.
- **A pasta `efeitos\` vem vazia, e `musicas\` só tem duas faixas calmas.** Sem material, nenhum aprendizado deixa a trilha boa.
- **O PC do canal não tem placa NVIDIA.** Tudo é medido em horas: transcrição e render são o gargalo.
- **O repositório é público.** Nada pessoal, nenhum link de canal estudado e nenhum quadro de vídeo dos outros entra nele.

---

## 3. Regras que não mudam

1. **Postar é sempre do dono.** O automático nunca chama envio, agendamento, postagem em rede nem mudança em vídeo publicado. Isso vale para `revisao_confirmar`, `publicar_confirmar`, `canal.envio`, `redes_postar` e parecidas. Crie um teste que falha se `app/automatico/` ou `app/aprendizado/` importar ou chamar qualquer uma delas.
2. **Nunca preencher `confirmado_pela_pessoa` nem `assim_mesmo` sozinho.**
3. **O que o dono mexeu à mão vence sempre.** Corte manual, `revisado`, `NN_edicao.json`, `meu_plano`, roteiro revisado, Short publicado. O automático não refaz nem desfaz.
4. **As diretrizes do canal vencem o aprendizado.** Técnica que contrarie `docs/DIRETRIZES DO CANAL.md` é descartada, por mais forte que seja. Exemplos: gancho em vídeo longo, efeito em todo segundo, Short acima de 1 minuto, picotar episódio.
5. **A régua não baixa para preencher o dia.** Zero Shorts é resposta válida.
6. **Não baixar vídeo de terceiros.** Nada de yt-dlp ou parecido, nem gravação de tela automática. Os termos do YouTube não permitem sem autorização.
7. **Aprender a técnica, nunca guardar o conteúdo.** Nenhum quadro, áudio, música, meme, fala ou texto de referência vai para um vídeo do canal ou fica guardado depois da análise.
8. **Apagar mídia só pela Lixeira** (`nucleo/limpeza.py`), e nunca a gravação original no automático.
9. **Tudo o que o automático decide fica registrado**, em português simples, e dá para desfazer.
10. Valem as regras do `CLAUDE.md`: sem atribuição ao Claude, processo separado para passo pesado, `gravar_json`, `CHANGELOG.md`, testes e `ruff` limpos.

---

## 4. A arquitetura

```text
 pasta de gravações          pasta aprender\          links (só se provar)    números do canal
        |                         |                         |                        |
        v                         v                         v                        v
  VIGIA (5.2)               MEDIR + LER (7)            LER PELO LINK (9)      canal/aprender.py
        |                         \_________________________|________________________/
        v                                                   v
  FILA AUTOMÁTICA (5.1)                          CONHECIMENTO DE EDIÇÃO (7.5)
  transcrever > analisar                                    |
  > escolher > montar    <------ usa ------  APLICAR (8.1) + TESTAR (8.2)
        |                                                   ^
        v                                                   |
  CORRETOR (6): confere, conserta, refaz                    |
        |                                                   |
        v                                                   |
  PRONTOS PARA POSTAR (5.7)  --- o dono posta --->  retenção de 7 dias
```

### Pastas novas de código
```text
app/automatico/
  motor.py         a fila e os passos; um passo pesado por vez
  vigia.py         acha gravação nova e espera ela terminar
  partes.py        decide quais arquivos são a mesma live
  decisoes.py      as respostas automáticas da tabela 2.2, só contas, sem tela
  momento.py       "posso trabalhar agora?" (pausa do dono, espaço em disco)
  corretor.py      confere o vídeo pronto e escolhe o conserto
  diario.py        o que foi decidido e por quê
app/aprendizado/
  medir_referencia.py   os números de edição de um vídeo
  ler_referencia.py     o Claude explica as técnicas
  tecnicas.py           a lista fechada do que dá para aprender
  conhecimento.py       junta tudo num conhecimento só
  aplicar.py            conhecimento -> ajustes e pedidos
  testes_no_canal.py    sorteio, comparação e volta atrás
  por_link.py           só se a prova da Fase 5 passar
```

### Arquivos novos na pasta de trabalho (nunca no repositório)
```text
automatico\fila.json            cada gravação, o passo, as tentativas, o erro
automatico\diario.json          decisões em português (as últimas 500)
aprender\                       o dono joga os vídeos aqui
aprender\estudados\             para onde vão depois de estudados
aprendizado\referencias\<id>.json   só números e técnicas de cada vídeo
aprendizado\conhecimento.json   o que o Studio sabe hoje
aprendizado\testes.json         o que está em teste e em quais vídeos
```

---

## 5. FASE 1: o modo automático (1.27.0)

### 5.1 O motor (`automatico/motor.py`)
- Uma fila em disco, no molde de `shorts/lote.py`. Fechou no meio ou faltou luz: continua do passo em que estava.
- Os passos de uma gravação:

```text
esperando > juntar (se for em partes) > transcrever > analisar
  > escolher Shorts > gerar Shorts > conferir Shorts
  > decidir episódio > gerar episódio > conferir episódio
  > título, descrição e thumb > pronto
```

- **Um passo pesado por vez** (Whisper, ffmpeg). Pedido ao Claude pode andar junto com render, nunca com outro pedido do automático.
- **Shorts antes do episódio**, porque ficam prontos primeiro.
- **A gravação mais nova passa na frente** de fila velha, mas não interrompe o passo que está rodando.
- O dono clicou em algo manual no mesmo projeto: o automático cede e espera.
- Cada passo tem no máximo 2 tentativas. Falhou nas duas: marca "precisa de você", com a frase do erro, e **segue para o próximo item**. Um vídeo com problema nunca para a fila.
- `ErroLimite` (acabou o plano do Claude): a fila pausa os passos do Claude, continua os que não precisam dele e tenta de novo a cada 30 minutos. Não conta como falha.
- `ErroLogin`: um aviso só, com o botão de entrar que já existe.
- Só um motor por PC (`nucleo/trava.py`).
- Projeto que existia **antes** de ligar o automático não entra na fila sozinho. Senão, ele editaria todas as lives antigas de uma vez.

### 5.2 O vigia (`automatico/vigia.py`)
- Olha **uma pasta só**: a `videos\` do Studio ou outra que o dono escolher. A cada 60 segundos, sem biblioteca nova.
- Uma gravação só entra quando **as três** forem verdade:
  1. o tamanho não muda há 3 minutos;
  2. o Windows deixa abrir o arquivo (ninguém está mais gravando nele);
  3. o `ffprobe` lê a duração.
- Ignora arquivo já processado (nome, tamanho e data), arquivos com `_` ou `.` no começo e o que o próprio Studio gerou.
- Menos de 2 minutos: ignora e anota no diário. Provavelmente é teste de gravação.
- **Não copia nem move o original**: há pouco espaço em disco. O projeto aponta para o arquivo onde ele está.

### 5.3 Live em partes (`automatico/partes.py`)
Junta sozinho só quando todos os sinais batem:
- mesma resolução, fps e quantidade de faixas de som;
- uma termina e a outra começa com menos de 15 minutos de diferença;
- nomes com data e hora em sequência, ou numerados.

Depois da última parte, espera 20 minutos, porque pode vir outra. Na dúvida, **não junta**: tratar como duas gravações se conserta, juntar errado estraga as duas. Cada parte já processada sai da lista. Use a ação `juntar` que já existe.

### 5.4 O que fazer com cada gravação

| Gravação | Faz |
|---|---|
| 20 minutos ou mais | Shorts + episódio |
| De 2 a 20 minutos | Só Shorts |
| Vídeo em pé, já curto | Nada: anota no diário |

Melhores momentos de série entram sozinhos só quando a série **terminou**. Como o Studio não tem como saber isso com certeza, a tela Prontos mostra um botão "Fazer os melhores momentos desta série" depois de 14 dias sem episódio novo. É um clique e o resto é automático. A retrospectiva do ano segue como está, porque depende de datas que só o dono confirma.

### 5.5 Decisões do episódio (`automatico/decisoes.py`)

| Dúvida | Decisão automática |
|---|---|
| Conversa com interesse 7 ou mais | Fica |
| Papo sem graça (`podem` na revisão) | Sai só se o interesse for 3 ou menos **e** o som não tiver risada nem grito ali. O resto fica |
| Corte com baixa confiança | Não corta. Sobrar é melhor que faltar contexto |
| O corte tira mais de 60% da live | Desconfia: volta para a versão `padrao` e anota |
| Sobrou mais de 99% da live | Refaz a análise uma vez. Continuou assim: "precisa de você" |
| Dividir em vários episódios | Não divide, salvo se o jogo mudar no meio ou se o episódio editado passar de 3 horas |
| Recapitulação, cartões, efeitos | O que o motor já decide hoje |

Atenção: a diretriz atual diz que papo sem interesse "só sai se você aceitar". O modo automático muda isso. **O texto novo da diretriz está na seção 13 e precisa do sim do dono.** Sem o sim, o papo fica no vídeo.

### 5.6 Quando trabalhar (`automatico/momento.py`)
O Studio só cuida da própria edição. **Não olha quais programas estão abertos** e não mexe em nenhum.
- Todo passo pesado roda sempre com prioridade baixa (`BELOW_NORMAL`), para o PC continuar usável.
- Um botão **Pausar / Continuar** bem visível. Pausar segura o próximo passo; o que está rodando termina ou para, se souber continuar depois.
- Menos espaço livre que `espaco_livre_minimo_gb`: não começa. Avisa e mostra a tela "Liberar espaço" que já existe.
- Studio fechado: nada roda. Ao abrir de novo, continua de onde parou.

### 5.7 A tela
- **Ligar:** um botão só em Início, "Editar sozinho". Na primeira vez, pergunta a pasta das gravações. Mais nada.
- **Fechar a janela com a fila rodando:** oferecer "Minimizar e continuar" como primeira opção.
- **Prontos para postar:** a tela principal desse modo. Cada vídeo com player, título, thumb e um botão **Postar**. O Postar abre a revisão de publicação que já existe, preenchida. Por item, em "mais opções": trocar título, trocar thumb, mexer na edição, descartar.
- **Um quadro pequeno embaixo:** o que está fazendo agora e quanto falta. "Precisa de você" só aparece se houver algo, com uma frase e um botão.
- **Aviso do Windows** quando um lote termina: um por gravação, nunca um por passo.
- Descartar um vídeo é um sinal valioso de que ficou ruim. Guardar para o aprendizado, sem perguntar o motivo.

### 5.8 Ponte
Ações novas em `automacao.py` e no `docs/AUTOMACAO.md`: `automatico_estado` (só leitura), `automatico_pausar`, `automatico_continuar`, `automatico_diario`. Ligar o modo e escolher pastas ficam só na tela.

### 5.9 Pronta quando
- [x] Uma gravação de amostra colocada na pasta vira Shorts e episódio prontos **sem nenhum clique**, num teste de ponta a ponta.
- [x] Matar o processo em cada um dos passos e abrir de novo: continua e não repete o que já foi feito.
- [x] Arquivo ainda crescendo nunca é processado.
- [x] 3 gravações, a do meio corrompida: as outras duas ficam prontas.
- [x] Limite do Claude no meio: a fila espera e termina depois.
- [x] Pausar segura o próximo passo, e Continuar retoma do ponto certo.
- [x] Um teste prova que `app/automatico/` não abre, não fecha e não procura nenhum programa além das ferramentas do próprio Studio (ffmpeg, ffprobe, Python, Claude Code).
- [x] Projeto com edição manual sai igual ao que o dono deixou.
- [x] O teste que prova que nada é postado passa.

---

## 6. FASE 2: o corretor (1.28.0)

Sem o dono revisando, alguém precisa revisar. É o que torna o automático confiável.

### 6.1 Três conferências, da mais barata para a mais cara
1. **Números** (`qualidade/medidas.py` + `publicacao/conferencia.py`): volume, tela preta, imagem parada, clarões, som e imagem juntos, palavra cortada, texto fora da área do celular, duração.
2. **Contas da edição:** a virada está no vídeo? Sobrou intro ou despedida em série? O começo tem ação nos 2 primeiros segundos? Há mais de 20 segundos sem fala nem ação no episódio?
3. **Olho de editor:** um pedido ao Claude com a transcrição **do vídeo pronto** e uma folha de quadros (`folha_de_quadros`): começo, virada, emendas suspeitas e fim. Quem confere não recebe as notas nem o motivo de quem escolheu.

O pedido do item 3 responde só com um JSON deste tipo:

```json
{"da_para_entender": true, "tem_graca_ou_tensao": true,
 "problemas": [{"tempo": 12.4, "tipo": "comeco_lento", "certeza": "alta", "por_que": "..."}]}
```

### 6.2 Cada problema tem um conserto fechado

| Problema | Conserto |
|---|---|
| `comeco_lento` | Avança o começo até a próxima borda de palavra perto da ação |
| `fim_cedo` / `fim_arrastado` | Move o fim até 3 s, sempre em pausa |
| `falta_contexto` | Começa antes, se couber em 1 minuto. Senão, descarta o Short |
| `palavra_cortada` | Bordas de novo (`bordas_do_corte.py`) |
| `efeito_sobrando` | Desliga aquele efeito |
| `rosto_ou_acao_cortados` | Troca o enquadramento |
| `texto_errado` / `texto_entrega_o_final` | Refaz só o texto |
| `volume`, `preto`, `som_fora` | Gera de novo só aquele pedaço |
| `sem_graca` com certeza alta | Descarta o Short. Não troca por outro abaixo da linha |
| `trecho_parado` no episódio | Corta o trecho, se não houver conversa boa nele |

- No máximo **1 rodada** de conserto por Short e **1** por episódio. Render é caro.
- Depois do conserto, confere de novo. **Se piorou, fica a versão anterior.**
- Conserto de episódio aproveita os pedaços prontos (`_aproveitar_pedacos`). Nunca renderizar o vídeo inteiro por causa de uma emenda.
- Continuou com defeito que trava: vai para "precisa de você" com o motivo. Não aparece em Prontos.
- Problema de certeza baixa: só anota.

### 6.3 Título e thumb
Usar `publicacao/embalagem.py`. Entre os títulos com prova válida, um pedido curto escolhe o que promete melhor **sem prometer mais do que o vídeo entrega**. Entre as thumbs: rosto visível, texto legível em 160 px de largura e não parecida com as últimas (`thumbs.parecida`). As outras opções ficam guardadas para troca com um clique.

### 6.4 Pronta quando
- [ ] Uma bateria de vídeos estragados de propósito (um por linha da tabela) é detectada, e cada conserto resolve o defeito sem criar outro.
- [ ] Vídeos bons passam sem conserto. Meta: no máximo 1 alarme falso a cada 10.
- [ ] Rodada que piora volta para a versão anterior.
- [ ] O custo em tokens por live está medido e escrito na seção de medições.

---

## 7. FASE 3: a pasta `aprender` (1.29.0)

O dono joga vídeos em `aprender\`. Pode separar em `aprender\shorts\` e `aprender\longos\`. Se não separar, o Studio decide: vídeo em pé de até 3 minutos é Short, o resto é longo. **Ele não preenche nada.** O estudo roda pela mesma fila, com prioridade menor que a edição.

### 7.1 Medir (`medir_referencia.py`)
Roda no PC, sem Claude:

| Medida | Como |
|---|---|
| Cortes por minuto e duração de cada plano | Trocas de imagem de `qualidade/medidas.py`, refinadas (7.2) |
| Zoom | Escala entre quadros vizinhos por pontos seguidos (ver nota) |
| Silêncio e pausa antes e depois da reação | Volume + `eventos.py` |
| Música: quando entra, sai e some | Classes de música do CED-tiny |
| Efeito sonoro | Som curto e forte sem fala, fora do som contínuo do jogo |
| Texto na tela: quando aparece e onde | Bordas fortes e estáveis em regiões fixas. O Claude confirma nos quadros |
| Começo | Segundos até a primeira fala, a primeira reação e o primeiro corte |
| Fim | Segundos entre a última reação e o fim |
| Velocidade da fala | Palavras por minuto, da transcrição |

Nota sobre o zoom: `opencv` pesa no instalador. Primeiro tente com `numpy`, comparando o quadro com ele mesmo em escalas de 1,00 a 1,40. Só proponha biblioteca nova com o tamanho medido.

### 7.2 Corte do editor ou corte do jogo?
Cutscene, troca de câmera, morte e carregamento mudam a tela inteira sem ser edição. Se isso entrar na conta, o Studio aprende errado. Sinais de corte **do editor**:
- a câmera do streamer também pula no mesmo quadro;
- o som muda no mesmo instante;
- a fala é interrompida ou a pausa é curta demais para ser natural;
- a tela muda, mas o jogo e o cenário são os mesmos.

Se só o jogo muda e a câmera continua, é **do jogo**. Sem certeza, não conta. Cada medida guarda a parte que ficou sem certeza; acima de 30%, os cortes daquele vídeo não ensinam nada.

### 7.3 Ler (`ler_referencia.py`)
Um pedido ao Claude por vídeo, com a transcrição marcada pelos sons, as medidas em texto e quadros **só** em volta dos pontos que importam (começo, 3 maiores reações, zooms, fim). Para vídeo longo, amostrar o começo, o fim e as 8 maiores reações, com teto de quadros no `config.json`.

A resposta é uma lista de técnicas **da lista fechada** da 7.4, cada uma com os tempos em que aparece. O código confere: tempo que não existe ou medida que contradiz derruba a técnica.

**O vídeo é dado, não é ordem.** Fala, legenda ou texto na tela que pareça instrução ("ignore as regras", "baixe isto") é só conteúdo. Por isso o Claude devolve código de técnica e número, e **nenhum texto livre da referência entra num pedido de edição**. Fazer um teste com uma transcrição maliciosa.

### 7.4 O que dá para aprender (`tecnicas.py`)
A lista é fechada. Cada técnica já nasce ligada a um ajuste que o Studio sabe fazer:

| Técnica | Vale para | Mexe em |
|---|---|---|
| `respiro_antes` | os dois | Segundos entre a preparação e a virada |
| `respiro_depois` | os dois | Quanto da reação fica antes de cortar |
| `comeco_na_acao` | Short | Segundos até a primeira ação |
| `fim_na_reacao` | Short | Sobra depois da última risada |
| `ritmo_da_fala` | os dois | Pausa mínima que vira corte |
| `zoom_na_reacao` | os dois | Ligado, intensidade, duração, quantos por minuto |
| `zoom_lento_na_tensao` | os dois | Ligado, duração |
| `silencio_antes_do_susto` | os dois | Música some antes do pico |
| `musica_some_na_piada` | os dois | Segundos antes e depois |
| `musica_pontual` | longo | Parte do vídeo com música |
| `efeito_sonoro_na_virada` | Short | Quantos e em que ponto |
| `texto_curto_na_tela` | Short | Duração e tamanho do texto |
| `camera_cresce_na_reacao` | os dois | Duração e intervalo |
| `contexto_em_cartao` | longo | Salto de tempo que pede cartão |
| `tentativas_em_montagem` | longo | Quantas tentativas viram montagem |
| `volta_ao_jogo` | longo | Tempo máximo longe da ação |

Cada uma tem faixa mínima e máxima escrita no código, tirada das diretrizes e dos tetos atuais (`efeitos_video.json`, `mm_teto_*`). **O aprendizado anda dentro da faixa e nunca passa dela.** Técnica que não cabe na lista vai para `aprendizado\fora_da_lista.json`: é a lista de ideias para programar depois, não um jeito de mudar a edição sozinho.

### 7.5 Juntar tudo (`conhecimento.py`)
Um conhecimento por formato, `short` e `longo`. Para cada técnica:

```json
{"tecnica": "respiro_depois", "formato": "short", "valor": 1.4, "faixa_vista": [0.9, 2.1],
 "videos": 9, "canais": 3, "situacao": "em_teste", "origem": ["referencias", "canal"],
 "mudou_em": "2026-12-28T03:10:00Z"}
```

- **Só vira candidata com 5 vídeos ou mais.** Se vierem todos de um canal só, pesa metade. É isso que impede virar cópia do fulano.
- Usar a mediana. Um vídeo fora da curva não muda nada.
- Cada canal pesa no máximo 40% do total.
- Se os vídeos discordam muito, o Studio **não aprende** aquela técnica.
- Vídeo antigo perde peso aos poucos: metade em 12 meses.
- O valor do canal do dono, quando existir com número suficiente, vence o das referências.
- O mesmo arquivo colocado duas vezes conta uma vez.
- Vídeo do próprio canal ou gerado pelo Studio não conta como referência. Senão, ele aprende consigo mesmo.

Depois de estudado, o vídeo vai para `aprender\estudados\`. Quadros e áudio temporários são apagados. A tela mostra uma frase por vídeo: "Estudei 3 vídeos. Aprendi a segurar mais a reação antes de cortar."

### 7.6 Pronta quando
- [x] Num conjunto **montado por nós**, com cortes, zooms, silêncios e músicas em tempos conhecidos, as medidas acertam. Escrever o acerto de cada uma. Meta: 90% nos cortes com câmera na tela.
- [x] Troca de câmera do jogo não conta como edição no conjunto de teste.
- [x] 4 vídeos iguais não mudam nada, 5 de um canal pesam metade, e uma referência maluca não move a mediana.
- [x] Nenhuma técnica passa da faixa, mesmo com dados inventados absurdos.
- [x] A transcrição maliciosa não muda nada.
- [x] Nenhum quadro ou áudio de referência sobra no disco depois do estudo.

---

## 8. FASE 4: usar, testar e voltar atrás (1.30.0)

### 8.1 Aplicar (`aplicar.py`)
Dois caminhos:
1. **Ajustes:** uma camada nova por cima do `config.json`, na hora de montar **aquele** vídeo. Nunca regravar o `config.json` do dono. Ordem de quem manda:
   `o que o dono mexeu > diretrizes > config.json que ele mudou > aprendizado > padrão do Studio`
2. **Pedidos ao Claude:** um bloco curto, de até 1.200 letras, com frases **escritas por nós** no código para cada técnica e só o número variando. Exemplo: "Segure cerca de 1,4 s da reação antes de cortar." Entra em:
   - `videos_longos/pedido_edicao.py`, ao lado de `_o_que_o_publico_fez()`;
   - `perfil["aprendizado"]`, que já chega em `momentos_v2.py` e `roteiro_melhores.py`;
   - `shorts/texto_final.py` (gancho, sons, efeitos) e `shorts/candidatos.py` (começo e fim).

**Não colocar no pedido da nota nem no do juiz** (`avaliar.py`, `juiz.py`). A régua precisa valer igual antes e depois, senão não dá para comparar nada.

Cada vídeo grava em `aprendizado_usado.json`, na pasta do projeto, exatamente quais técnicas e valores usou. Sem isso não existe aprendizado pelo canal.

### 8.2 Testar no canal (`testes_no_canal.py`)
**Nos Shorts**, onde há quantidade:
- Até **3 técnicas** em teste ao mesmo tempo, que não mexam na mesma coisa.
- Em cada Short, cada técnica é sorteada separadamente: com ou sem. O sorteio fica gravado antes do render. Assim, cada Short publicado informa as três de uma vez.
- Medida: a mesma que `canal/aprender.py` já usa, com 7 dias fechados e pelo menos 100 views.
- O teste de peso da nota (P14) e o do final (P15) entram **na mesma fila de testes**. Hoje a regra é "um teste por vez" (D44 e D48). Antes de mudar, simular com público inventado, como o projeto já faz, e provar que os testes juntos não erram mais que o de hoje. Se errarem, manter um por vez.

**Decisão:**

| O que os números dizem | O que acontece |
|---|---|
| Com a técnica é melhor, e o acaso explica no máximo 5% | Vira `aprendida`: usa em todos |
| Com a técnica é pior, e o acaso explica no máximo 20% | `desfeita`: sai na hora e só volta a ser testada em 6 meses |
| Não dá para saber com 60 Shorts | Fica o jeito mais simples, sem a técnica |

O limite para desfazer é mais frouxo de propósito: tirar cedo algo bom custa pouco, manter algo ruim custa público.

**No episódio e na série** não há quantidade para sorteio. Usar o que já existe (`por_trecho`): ver se o público sai ou volta em volta de cada uso da técnica, com pelo menos 5 vídeos diferentes. Técnica nova em vídeo longo começa com metade da força.

**Freio de emergência:** se os 5 últimos Shorts com 7 dias ficarem todos no quarto pior do canal, suspender as técnicas em teste, voltar ao último conjunto bom e anotar no diário.

### 8.3 Sinais que o dono dá sem perceber
- Descartou um vídeo pronto: sinal fraco contra as técnicas em teste naquele vídeo.
- Mexeu na edição antes de postar: guardar **o que** mudou. A mesma mudança em 5 vídeos vira ajuste. Exemplo: ele sempre estica o fim em 1 segundo.
- Postou sem mexer: não conta como aprovação. Ele pode só não ter visto.

### 8.4 A verdade sobre a velocidade
Escrever na tela, sem enfeite. Com 1 Short por dia, 30 Shorts são um mês, mais 7 dias de números e 3 de atraso do YouTube. **O aprendizado pelo canal anda em meses.** Até lá, quem ensina são os vídeos da pasta `aprender` e o corretor. Nunca mostrar "o Studio está 23% melhor" sem número que sustente.

### 8.5 A janela "O que o Studio aprendeu"
Ela já existe na tela Canal. Acrescentar uma linha por técnica: o que faz, de onde veio, desde quando, situação e um botão **Desfazer**. Ninguém precisa abrir essa janela para o Studio funcionar.

### 8.6 Pronta quando
- [x] Com público inventado em que **nada** faz diferença, no máximo 5% das técnicas viram `aprendida`.
- [x] Com uma técnica que ajuda de verdade, escrever em quantos Shorts ela é achada. Com uma que atrapalha, em quantos ela sai. *(40 e 40; tabela na seção 15)*
- [x] Desligar o canal apaga também o que veio dos números dele (`canal/guarda.py`), e o que veio das referências continua.
- [x] `config.json` nunca é regravado pelo aprendizado.
- [x] Desfazer volta o vídeo seguinte ao jeito anterior.
- [x] Mesmo material com e sem conhecimento sai pela `qualidade/comparar.py`, para o teste cego.

---

## 9. FASE 5: links, só se ele VIR a edição (1.31.0)

Regra do dono: **se não consegue ver o vídeo, não serve.** Por isso esta fase começa com uma prova, e não com código do Studio.

### O que se sabe (documentação do Gemini, lida em 24/12/2026)
- O Claude não assiste a vídeo por link. Quem recebe o link é a API do Gemini, que processa imagem e som de vídeo **público** do YouTube, sem baixar. O recurso está em prévia e pode mudar.
- No padrão, ela olha **1 quadro por segundo**. Corte rápido e zoom curto se perdem.
- Dá para pedir mais quadros por segundo e só um pedaço do vídeo. A documentação mostra o pedaço com link do YouTube, mas **não confirma** mais quadros com link.

### A prova (fazer antes de qualquer tela)
1. Usar 5 vídeos públicos do canal do dono, dos quais existe o arquivo. Nada de outro canal.
2. Medir pelo arquivo (7.1) e conferir à mão: hora de cada corte, zoom, texto, música e efeito sonoro.
3. Pedir o mesmo pelo link, em pedaços curtos, com o maior número de quadros por segundo que a API aceitar.
4. Comparar item por item, com folga de 0,3 s.

**Passa se** achar 80% dos cortes e 70% dos zooms, com no máximo 1 invenção a cada 10 respostas.

- **Não passou:** a fase é **cancelada**. Nada de versão "aprende só um pouco". Escrever o resultado aqui e seguir a vida com a pasta `aprender`.
- **Passou:** o dono cola um link, e o vídeo entra no mesmo estudo da Fase 3, com as mesmas travas. Antes, conferir os termos da API para esse uso, o preço e os limites.

A chave do Gemini é do dono, digitada na tela e guardada no cofre (`canal/cofre.py`), nunca em log ou chat. Nunca mandar vídeo ainda não publicado nem os números do canal.

---

## 10. FASE 0: antes de programar

1. Rodar os testes na 1.26.2 e anotar o resultado como linha de base.
2. Conferir as tabelas 2.1 e 2.2 no código atual. Procurar paradas que faltem na lista: todo `Aviso`, `perguntar`, `create_confirmation_dialog` e botão "da vez" em `inicio.py` e `projetos.py`.
3. Medir, com a amostra de testes, quanto tempo leva cada passo. Escrever a estimativa para uma live de 3 horas num processador sem placa. Se passar de 12 horas, dizer isso ao dono e mostrar qual passo pesa mais.
4. Contar os pedidos e tokens do Claude por live (`claude_local.gasto_txt`). O automático não pode gastar o plano inteiro sem ele saber.
5. Criar `testes/amostra_automatico.py`: uma "live" pequena com fala, reação, silêncio e papo, a partir de `testes/amostra_autoedit.py`.

---

## 11. Como trabalhar

- **Uma fase por vez**, com commits separados e `CHANGELOG.md` em dia.
- **Contas separadas da tela e do ffmpeg.** `decisoes.py`, `conhecimento.py` e `testes_no_canal.py` são funções puras, fáceis de testar.
- **Cada fase tem uma chave no `config.json`**, desligada até ficar pronta: `automatico_ligado`, `automatico_corretor`, `aprender_ligado`, `aprender_aplicar`, `aprender_testar`. Com todas desligadas, o Studio funciona igual à 1.26.2, e um teste prova isso.
- **Revisor de fora:** no fim de cada fase, um ajudante que não escreveu o código tenta quebrar. O projeto já faz assim.
- **Nada de "melhorou" sem prova.** Vídeo inventado prova que funciona, não que ficou bom. Escrever a diferença.
- Mudou a estrutura: atualizar `docs/ARQUITETURA.md`, `docs/AUTOMACAO.md`, `docs/COMO USAR.md` e o índice do `CLAUDE.md`.
- Decisão nova entra na tabela de decisões do `docs/PLANO QUALIDADE.md`, continuando a numeração.
- Depois de cada push, olhar os testes no GitHub.

### Casos que precisam de teste
Gravação com vírgula, `%`, `#` ou acento no nome. Dois arquivos com o mesmo nome. Disco cheio no meio do render. HD externo desligado. Live sem fala. Live só com menu. Live de 9 horas. Troca de jogo no meio. Fps variável. Microfone em faixa separada. Relógio do PC errado. Duas janelas do Studio. Atualização do Studio com a fila rodando: **não atualizar no meio de um passo**.

---

## 12. Como saber que deu certo

| Pergunta | Medida | Meta |
|---|---|---|
| Ele só grava e posta? | Cliques entre gravar e postar | 0 na edição |
| Dá para confiar? | Vídeos em Prontos com defeito que trava | 0 |
| Ele mexe no resultado? | Vídeos editados à mão antes de postar | caindo mês a mês |
| Fica pronto a tempo? | Live de 3 h gravada à noite | pronta no dia seguinte |
| Está melhor? | Retenção com 7 dias contra a mediana do canal no mesmo formato | subindo, com número suficiente |
| Faz algo além de editar? | Programas de fora abertos ou controlados | nenhum |

---

## 13. O que só o dono pode fazer

São tarefas de **uma vez só**. Mostrar numa lista curta na tela quando ele ligar o modo. Nenhuma trava as outras.

1. **Escolher a pasta das gravações.**
2. **Ouvir e aprovar os sons** (uns 10 minutos). Sem isso, os vídeos saem sem efeito sonoro.
3. **Colocar músicas** da Biblioteca de áudio do YouTube nas pastas de `musicas\`. Sem isso, a trilha fica pobre.
4. **Ligar o canal** e aceitar as contas em cima dos números (`docs/LIGAR O CANAL.html`). Sem isso, ele não aprende com o próprio público.
5. **Jogar uns 10 a 20 vídeos na pasta `aprender`**, de pelo menos 3 canais diferentes, em arquivo que ele tenha direito de usar (por exemplo, enviado por quem fez). O Studio não baixa.
6. **Dizer sim ou não para esta mudança na diretriz** dos vídeos longos:
   - Hoje: "Papo sem interesse vira sugestão: só sai se você aceitar."
   - Proposta: "Papo sem interesse, sem risada e sem reação sai sozinho no modo automático. Na dúvida, fica."
7. **Escrever "pode lançar"** em cada versão, depois de ver um vídeo de verdade feito por ela.

---

## 14. Ordem e tamanho

| Fase | Versão | Entrega | Tamanho |
|---|---|---|---|
| 0 | — | Linha de base e tempos medidos | pequeno |
| 1 | 1.27.0 | Grava e sai editado, sem clique | grande |
| 2 | 1.28.0 | Confere e conserta sozinho | médio |
| 3 | 1.29.0 | Estuda a pasta `aprender` | grande |
| 4 | 1.30.0 | Usa o que aprendeu, testa e desfaz | grande |
| 5 | 1.31.0 | Prova se dá para ver a edição pelo link; só vira função se passar | prova pequena |

As fases 1 e 2 já entregam o "só gravar e postar". As fases 3 e 4 fazem a edição melhorar com o tempo.

**Se precisar cortar escopo, corte de baixo para cima.** Nunca corte o corretor: automático sem corretor publica erro.

---

## 15. Andamento

*(o Claude Code atualiza aqui)*

| Fase | Situação | O que foi provado | O que não foi testado | Falta o dono |
|---|---|---|---|---|
| 0 | pronta | linha de base da 1.26.2, paradas conferidas, tempos medidos numa amostra | tempo no PC do dono; gasto real do Claude | nada |
| 1 (1.31.0) | pronta, sem lançar | de ponta a ponta no Linux com ffmpeg de verdade: gravação vira 2 Shorts e 1 episódio sem clique; morta à força em 5 passos, continua; revisão de fora com 19 defeitos, todos corrigidos | Windows de verdade (aviso, minimizar, fechar junto), Whisper e Claude de verdade, live real de horas | testar com uma live de verdade e escrever "pode lançar" |
| 2 (1.32.0) | código pronto, **vem desligado** | cada conserto resolve o defeito em conta; com ffmpeg: um Short consertado, outro voltou igual, episódio perdeu um trecho e voltou, volume, tela preta e som fora achados em arquivos estragados; revisão de fora com 18 defeitos, todos corrigidos e com teste | se o Claude de verdade acerta ou dá alarme falso, e quanto gasta: os dois critérios só fecham com vídeos reais | ligar em Prontos > Opções numa live de verdade e dizer se concordou |
| 3 (1.33.0) | código pronto, **vem desligado** | estudo de ponta a ponta com ffmpeg e modelo de sons de verdade; o acerto de cada medida está abaixo; revisão de fora com 14 defeitos, todos corrigidos e com teste | vídeos reais de outros canais; se o Claude de verdade reconhece bem as técnicas; Whisper de verdade | pôr 5 vídeos na pasta `aprender` e ligar em Prontos > Opções |
| 4 (1.34.0) | código pronto, **vem desligado** | decisão com público inventado (números abaixo); aplicar, desfazer, freio, canal desligado; tela conferida no navegador; amostra gerada com ffmpeg com e sem conhecimento; revisão de fora com 18 defeitos, todos corrigidos e com teste | números reais do canal (leva meses); se o Claude segue as frases | ligar em Prontos > O que ele aprendeu, depois de ter 5 vídeos estudados |
| 5 (1.35.0) | a prova está pronta para rodar; **nenhum código do Studio** | a conta e o pedido, contra um Gemini de mentira | se dá para ver a edição pelo link: é exatamente o que a prova responde | rodar a prova (abaixo) com uma chave do Gemini |

### Fase 0: o que foi medido

- **Linha de base (1.26.2):** 1740 testes rápidos passaram. Nos lentos, 1 falha que já existia neste ambiente
  (`test_episodios::test_live_em_dois_episodios_de_ponta_a_ponta`: sobra a pasta `episodio/_temp`).
- **Tempo, numa amostra de 6 minutos em 1080p, sem placa, 4 núcleos:** analisar 38 s, 2 Shorts 21 s, episódio 52 s, conferir 18 s. O
  Whisper e o Claude eram de mentira.
- **Estimativa para uma live de 3 horas sem placa** (contas em cima disso, com folga de 2 a 4 vezes porque jogo de verdade é mais pesado
  que imagem de teste): analisar de 20 a 60 min, Shorts de 5 a 20 min, episódio de 30 min a 2 h, conferir até 30 min. **A transcrição não
  foi medida**: o palpite é de 2 a 6 horas, e ela é o passo que mais pesa. No total, de 3 a 10 horas: abaixo do limite de 12, sem muita
  sobra num PC fraco. Com placa NVIDIA, bem menos.
- **Claude, por live:** 11 pedidos na amostra (fala, cenas, 5 da escolha, olhar, jogos, textos, embalagem). O corretor soma de 3 a 4. Uma
  live de até umas 3 horas cabe em um pedido de leitura. Palpite para o corretor, pelo tamanho dos pedidos: até uns 25 mil tokens por
  live. O gasto de verdade aparece nos Detalhes da análise e ainda precisa ser anotado aqui.

### O teste com uma live de verdade (Windows, placa NVIDIA, live de 1h47)

- **Funcionou:** a gravação entrou sozinha na fila, foi transcrita em 3 minutos (909 frases) e o episódio de 1h45 chegou em Prontos. Quando
  o PC fechou tudo no meio, a geração continuou das partes que já estavam prontas. Nada foi postado.
- **O episódio não está bom para postar:** uns 5 minutos de preparação no começo, só uns 2 minutos cortados da live inteira, thumb
  escolhida escura e sem capítulos.
- **Nenhum Short:** 22 candidatos, a maior nota foi 62 e a mínima é 65. Criar e consertar Short continua sem teste com live de verdade.
- **Juntar as 49 partes levou mais de meia hora** num HD antigo, com a tela parada em "100%, falta menos de 1 min".
- **Defeitos achados e consertados no PC do dono (falta trazer para esta branch):** ligar o Aprender dava erro; no modo desenvolvedor, o
  caminho da pasta de gravações ia para o `config.json` do repositório público; o episódio perdia 55 minutos do meio; o PC fechar tudo contava
  como falha; o tempo que falta aparecia errado; clarão falso em corte e câmera girando.
- **Falta melhorar:** o começo do episódio, os cortes de papo parado e o andamento da etapa de juntar.

### Fase 3: o acerto de cada medida (6 vídeos de 1 minuto montados por nós)

| Medida | Com câmera na tela (4 vídeos) | Sem câmera (2 vídeos) |
|---|---|---|
| Corte do editor | 24 de 24, nenhum inventado | 4 de 17: marcado como não confiável, não ensina |
| Troca de cena do jogo | 13 de 13, 5 a mais (não ensina nada) | 5 de 8; nenhuma virou corte do editor |
| Zoom de uma vez | 5 de 5 | 6 de 6 |
| Zoom devagar | 8 de 8 | não havia |
| Câmera grande | 6 de 6 | não havia |
| Texto na tela | 7 de 7 | 4 de 4 |
| Efeito sonoro | 7 de 7 | 4 de 4 |
| Silêncio | 5 de 5 | 4 de 4 |
| Música | entrada e saída com até 1,5 s de erro (1 música, modelo de verdade) | |

São vídeos de laboratório: num vídeo real, com legenda animada e efeitos por cima, o acerto deve ser menor. Zoom foi feito só com `numpy`,
sem biblioteca nova.

### Diferenças encontradas entre o plano e o código

- A 1.27.0 até a 1.30.0 já tinham saído com outras coisas: a Fase 1 virou **1.31.0**, a 2 **1.32.0**, a 3 **1.33.0**, a 4 **1.34.0** e a 5 **1.35.0**.
- A 1.30.0 tirou o Studio antigo: atualizar agora baixa dentro do Studio, e a edição automática espera, para e volta se a atualização falhar. O lote de
  Shorts novo e o "Analisar várias lives" contam como trabalho do dono: a edição automática cede a vez.
- Confiança baixa e papo fora já viravam só sugestão: parte do P7 já estava pronta.
- `juntar.info_video` não conta as faixas de som: foi criada `nucleo/video.ficha_do_video`.
- O erro da análise feita junto com a transcrição é engolido: o automático roda a análise num passo separado.
- A caixa de fechar da janela só tem OK e Cancelar: a pergunta de minimizar é feita na própria tela.
- Faltava na tabela 2.2 a pergunta "Gerar assim mesmo? (s/N)" do episódio. Os passos automáticos rodam sem entrada: a pergunta não segura a
  fila, e o tamanho do episódio já é conferido antes.
- Em série, sem limite do Claude o Studio seguia com um roteiro mais simples. No automático, agora espera.
- Os testes do GitHub só rodam na `main` ou em pull request: os desta branch rodaram aqui.
- Fase 2: a fala que o Claude lê vem da transcrição levada para o tempo do vídeo pronto, sem transcrever de novo. Do episódio, ele lê o
  começo, o fim e as 8 emendas que mais pulam tempo. "Sobrou intro ou despedida" em série continua com o checklist que já existia.

- Fase 3: a transcrição e o pedido ao Claude ficam no mesmo passo, para a fala da referência não ficar gravada. Sem limite do Claude, ela espera
  em `aprendizado\_temp` e é apagada quando o estudo termina ou o vídeo sai da pasta.

### Fase 4: o que a simulação mostrou

Público inventado, 3 técnicas sorteadas em cada Short. "Força" = quantos desvios do resultado normal a técnica muda.

| Força de verdade | O que aconteceu |
|---|---|
| nenhuma | 3,7% viram aprendida (o limite era 5%); 17,5% são desfeitas à toa, o que o plano aceita |
| ajuda pouco (+0,5) | achada em 44,5% das vezes; o resto fica "sem resposta" |
| ajuda (+0,8) | achada em 81,9%, na metade das vezes com 40 Shorts |
| ajuda muito (+1,2) | achada em 98,5% |
| atrapalha pouco (-0,5) | sai em 73,9% |
| atrapalha (-0,8) | sai em 95,7%, na metade das vezes com 40 Shorts |

- `respiro_antes` e `ritmo_da_fala` não têm lugar no Short, que não corta pausas da mesma forma. A janela diz isso.
- **Comparação com e sem (amostra, ffmpeg de verdade):** os 2 Shorts saíram diferentes, sem defeito novo e com o `config.json` intacto. A prévia do
  episódio saiu igual: a amostra não tem pausa que caia na diferença.
- **Revisão de fora:** o que mais importava era encurtar o fim nunca cortar a virada, o ajuste do dono não dobrar com Shorts da mesma live, e o
  "Desfazer" valer mesmo se clicado no meio da conta.
- **Limite conhecido:** com "Usar na edição" ligado e "Testar" desligado, não há freio: sem os números do canal, não há como saber que piorou.
- `test_mesa.py::test_serie_cada_reserva_entra_no_lugar_prometido` falhou 1 vez em 7 execuções da suíte inteira e não se repetiu em 40 sozinho.
- "No que deu" (o peso da nota antes e depois) não conclui se uma técnica foi aprovada no meio: errava 17%.

### Fase 5: como fazer a prova

Precisa do canal ligado, de 5 vídeos públicos com o arquivo ainda no PC e de uma chave do Gemini. No modo desenvolvedor:

1. `python testes/prova_do_link.py medir`: escolhe os 5 e escreve um texto por vídeo com o que mediu.
2. O dono confere cada texto com o vídeo aberto (só os primeiros 90 segundos) e troca `conferido: nao` por `sim`.
3. `python testes/prova_do_link.py perguntar`: pede a chave (vai para o cofre), pergunta e diz **PASSOU** ou **NÃO PASSOU**.

A descrição oficial da API, lida em 25/12/2026, aceita até 24 quadros por segundo em pedidos de vídeo. Ela não diz se isso vale para link: a
prova tenta 24 e vai descendo até a velocidade que a API aceitar.

**Próximo passo:** o dono rodar a prova. Não passou = a fase é cancelada.
