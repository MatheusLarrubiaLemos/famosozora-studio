<!-- Plano "qualidade de vídeo em primeiro lugar": as fases, as decisões, as medições e o próximo passo.
     Serve para outra conversa continuar o trabalho só por este arquivo. Atualize no fim de cada etapa. -->
# Plano Qualidade

**O foco do Studio passa a ser um só: vídeos e Shorts bons de assistir.** Toda mudança responde a uma pergunta: *"o vídeo
que sai ficou melhor para quem assiste?"*. Função que não melhora o vídeo, a publicação ou o que o Studio aprende com os
números do canal fica de fora.

São cinco produtos, todos feitos das lives do canal: **a live** (só a embalagem), **o episódio** (vídeo editado da live),
**os melhores momentos de cada série**, **os Shorts** e **a retrospectiva de fim de ano**.

- Começou em 22/12/2026, em cima da 1.20.0 (commit `0418364`).
- **Próximo passo:** está na seção 9, sempre atualizado.

---

## 1. Como continuar este trabalho

1. Leia `CLAUDE.md`, este arquivo, `docs/DIRETRIZES DO CANAL.md` e a parte do `docs/ARQUITETURA.md` que for mexer.
2. Trabalhe na branch deste plano (hoje `claude/jolly-meitner-bbaxhx`), nunca direto na `main`. Uma sessão do Claude por
   vez nos mesmos arquivos.
3. Ambiente no Linux: Python 3.12 com `tkinter`, `pip install -r requirements-dev.txt`, `ffmpeg` e `xvfb-run`.
4. Testes: `python -m pytest -q -n 4` (rápidos) e `xvfb-run -a python -m pytest -q -m lento` (de ponta a ponta, uns 11
   minutos se forem divididos em 4 grupos ao mesmo tempo). As telas antigas (`test_telas.py`) vão **sozinhas** num processo:
   junto com outros testes, o Tkinter derruba tudo no meio. Código: `python -m ruff check app testes`.
5. Trabalho dividido entre ajudantes (subagentes): cada um numa cópia própria do repositório (`git worktree`), criada a
   partir desta branch, e com arquivos diferentes. No fim de cada fase, um ajudante que **não escreveu** o código tenta
   quebrar o resultado.
6. **Depois de cada push, olhar o resultado dos testes no GitHub.** Lá não tem ffmpeg nos testes rápidos: teste rápido que precise
   dele falha só lá e segura a versão.

### Portões (o que só anda com o "sim" do dono)
- Nada vai para a `main` nem vira versão sem o dono escrever **"pode lançar"** (depois, `/lancar-versao`).
- Nenhum vídeo de verdade é enviado, agendado, mudado ou apagado no YouTube sem o dono confirmar **aquele item**. Vale
  também para título, descrição e vídeo relacionado de vídeo antigo.
- Senha, conta e chave: quem digita é o dono, na tela dele. Nunca no chat, no repositório ou em log.
- Regra nova que contrarie `docs/DIRETRIZES DO CANAL.md`: propor o texto e esperar. Código e diretriz não se contradizem.

---

## 2. Perguntas ao dono (sem resposta, vale o padrão)

| # | Pergunta | Padrão em uso até ele responder | Resposta |
|---|---|---|---|
| 1 | O fim do Short continua com 3,5 s borrados e INSCREVA-SE ou termina seco, na risada? | fazer os dois e alternar, para medir no canal | — |
| 2 | Pode enviar pela API oficial do YouTube? | fazer, testar com **um** vídeo privado (com o sim dele) e manter o jeito atual como reserva | — |
| 3 | Quanto dura o vídeo de melhores momentos de uma série? | gerar a mesma série em duas durações (2 e 6 min por hora jogada) e ele escolhe assistindo | — |
| 4 | Retrospectiva 2026: qual período e quando sai? | o ano inteiro, entre 27/12 e a primeira semana de janeiro | — |
| 5 | Com o canal ligado, o Studio pode fazer contas em cima dos números do YouTube (mediana, quedas, aprendizado)? O YouTube tem uma regra contra "números novos" sem permissão (decisão D41) | a tela pergunta; sem resposta, só aparecem os números do YouTube | — |

Também precisa dele: dizer se há outra sessão do Claude Code aberta neste repositório; 2 lives já transcritas (uma solo e
uma com amigos) e uma série, no PC dele, para o "antes e depois"; marcar uns 20 Shorts bons e 20 ruins (o **kit ouro**).

### Textos novos para `docs/DIRETRIZES DO CANAL.md` (aprovados pelo dono em 24/12/2026, já nas diretrizes)
A 1.22.0 muda três regras dos Shorts que estão escritas nas diretrizes, e a 1.23.0 completa uma dos vídeos longos. Código e
diretriz não podem se contradizer: os textos abaixo só entram com o "sim" dele, e cada versão só é lançada depois disso.

| Regra | Hoje | Proposta |
|---|---|---|
| Shorts, 3 (gancho) | "a abertura (cold open) é o melhor momento do corte. Depois vem o corte inteiro, com uma transição suave entre os dois." | "**Abertura:** o primeiro quadro já mostra ação ou um rosto reagindo. Se o corte demora para esquentar, entra um gancho de 1 a 2,5 segundos que mostra a tensão e **não entrega a piada**; se não demora, o Short abre direto na ação." |
| Shorts, 4 (final) | "banner de inscrição + chamada pro vídeo completo (o Studio coloca sozinho)." | "**Final:** o Studio alterna entre dois jeitos, para os números do canal dizerem qual é melhor: 3,5 segundos com INSCREVA-SE, ou o corte seco logo depois da reação." |
| Shorts, 8 (nota) | "`nota` (1 a 10)" | "`nota` de 0 a 100, somando cinco pontos: tem virada (25), dá para entender sozinho (20), prende nos 2 primeiros segundos (20), reação (20) e funciona no celular (15). Quem não passa da linha (hoje 65) não vira Short, e a linha **não baixa para preencher o dia**: dia sem Short bom usa o estoque." |
| Vídeos longos, última (1.23.0) | "Só sai o que realmente não tem nada acontecendo (espera, menu, tela parada, papo sem nada), sem picotar." | a mesma frase, mais: "**Conversa boa (fofoca, história, piada com amigos) fica, mesmo com o jogo parado.** Papo sem interesse vira sugestão: só sai se você aceitar." |

O resto das diretrizes continua igual.

---

## 3. Diagnóstico confirmado na 1.20.0

Conferido lendo o código em 22/12/2026. Os 16 pontos se confirmaram.

| # | O que acontece | Onde | Fase |
|---|---|---|---|
| 1 | O Short é escolhido só pela transcrição: risada, grito, silêncio e tela não chegam ao Claude | `shorts/pedido_cortes.py:124-148` | 3 |
| 2 | Uma resposta só, sem comparar nem vetar corte sem graça | `shorts/cortes_com_claude.py:77-141` | 3 |
| 3 | O Short não tem zoom, tremor, congelar nem câmera lenta | `shorts/montagem.py:75-160` | 3 |
| 4 | No layout "camera" (o padrão) não aparece título nem texto de gancho | `shorts/legendas.py:358-376` | 3 |
| 5 | O gancho repete o melhor pedaço (2 a 5 s) e pode entregar a piada | `shorts/pedido_cortes.py:138-139` | 3 |
| 6 | O volume do Short não é normalizado (só um limitador, e só quando tem música ou efeito) | `shorts/montagem.py:242-262` | 3 |
| 7 | A pasta `efeitos/` vem vazia e só `musicas/geral` tem faixas | `efeitos/`, `musicas/` | 3 |
| 8 | O episódio só corta e emenda: sem cartão, J/L-cut, zoom ou trilha | `videos_longos/editar_episodio.py` | 4 |
| 9 | A retrospectiva usa o motor antigo: sem zonas, bordas, trilha e volume final | `videos_longos/compilacao.py`, `gerar_compilacao.py` | 1 |
| 10 | O Studio só aprende com a série, e com a retenção lida à mão | `videos_longos/aprendizado_serie.py:39-183` | 5 |
| 11 | Thumb sugerida só existe para a série, e é um quadro puro | `videos_longos/kit_serie.py:158` | 5 |
| 12 | Sem placa NVIDIA vai tudo para o x264 (o PC do canal tem Intel Iris) | `nucleo/video.py:164` e quem usa | 2 |
| 13 | O zoom treme e mira sempre o centro da tela | `videos_longos/imagem_melhores.py:159`, `transicoes.py:137` | feito já |
| 14 | O vídeo da série sai curto (2 min por hora, trava de 1 a 3) | `videos_longos/roteiro_melhores.py:47-95`, `interface_web/paginas.py:629-633` | feito já |
| 15 | O Short sugerido pela série entra cru no `cortes.json` | `videos_longos/kit_serie.py:95-131` | 3 |
| 16 | O "vídeo relacionado" do YouTube não é preenchido nem cobrado | `publicacao/pacote.py` (`texto_pedido`) | feito já |

---

## 4. Linha de base (22/12/2026, Linux, sem vídeo real)

| Medida | Resultado |
|---|---|
| Testes rápidos | 474 passaram em 13 s |
| Testes lentos | 93 passaram, 1 pulado, 1 falhou: `test_telas.py::test_publicacao_seleciona_varios_de_uma_vez` (a lista não é desenhada na tela virtual deste ambiente; já falhava antes) |
| `ruff` | limpo |
| Detector de sons (CED-tiny) nos 13 sons de teste do modelo | risada, fala, tiro, música etc. certos; 9 ms por janela de 2 s em 2 núcleos (uns 50 s para 3 h de live) |

### Os cinco vídeos da amostra, feitos pela 1.20.0
Vídeos de mentira de `testes/` (`python -m qualidade.comparar --amostra`), medidos por `app/qualidade/medidas.py`:

| Vídeo da amostra | Duração | Volume (certo: −14 LUFS) | Pico (máx. −1 dBTP) | Palavras cortadas | O que a medição apontou |
|---|---|---|---|---|---|
| Short com gancho | 15 s | **−26,1** | −10,7 | 0 | volume baixo demais |
| Short direto ao ponto | 13 s | **−27,6** | −16,3 | 0 | volume baixo demais e 2,7 s de silêncio total |
| Prévia do episódio (32 s) | 32 s | −29,2 | −16,7 | 0 | nada (a prévia não passa pelo acerto final do volume) |
| Série, vídeo completo | 2 min 32 s | −14,0 | −8,1 | não medido | nada |
| Série, Top 9 | 2 min 35 s | −14,0 | −7,7 | não medido | nada |

O número confirma o item 6 do diagnóstico: o Short sai muito mais baixo que o resto do YouTube. O conserto é da Fase 3.

**Ainda falta o "antes" com vídeo de verdade**: neste ambiente não há live. O dono roda Configurações > Qualidade no PC dele.
Nada aqui pode ser chamado de "melhorou" só com vídeo de teste.

---

## 5. Fases

Situação: ⬜ não começou · 🟨 em andamento · ✅ pronta e provada · 🟦 pronta no código, falta o dono conferir.

As versões são pequenas para dar para lançar aos poucos. Cada uma tem a sua seção no `CHANGELOG.md`.

### Fase 0 · Linha de base e kit ouro (1.21.0) 🟦
- Comando único para o PC do dono: gera o mesmo material com a 1.20.0 e com a versão nova, mede os dois e monta uma página
  com o "antes e depois", inclusive em teste cego (sem dizer qual é qual).
- Kit ouro: tela simples para marcar Shorts como "bom" ou "ruim" com uma frase. Fica na pasta de trabalho, nunca no
  repositório.
- Pronta no código: `app/qualidade/`, Configurações > Qualidade e `Medir qualidade.bat`. A linha de base com vídeo de mentira
  está na seção 4.
- **Falta o dono:** rodar a comparação com vídeos de verdade no PC dele e marcar o kit ouro (uns 20 bons e 20 ruins).
- **Pronta quando:** a linha de base está na seção 4 com números e arquivos.

### Fase 1 · Série na duração certa e retrospectiva 2026 (1.21.0) 🟨
É a única com data marcada.
1. 🟦 Duração: soltar a trava de minutos por hora (código e tela), pedir mais candidatos por hora, rever piso, momentos por
   episódio, tamanho do momento e o teto da parte, e atualizar a seção B1 do manual. O freio continua sendo o material bom.
   Pronta no código, com a versão curta para comparar (`videos_longos/duas_duracoes.py`). **Falta o dono assistir às duas
   durações de uma série de verdade e escolher.**
2. 🟦 A retrospectiva usa o motor da série (zonas, bordas, momentos, roteiro, render, trilha e volume). Fontes em ordem de
   data; cartela e selo "Jogo · mês"; no máximo 30% do tempo por jogo; cada fonte com a sua câmera e o seu tamanho.
   Projetos antigos de `compilacao.py` continuam abrindo. Pronta no código, com tela de criação, revisão e ponte.
3. 🟦 Banco de momentos (`autoedit/banco_momentos.py`, `sqlite3`, na pasta de trabalho): toda live analisada alimenta.
4. 🟦 Triagem barata do ano (`videos_longos/triagem.py`): sons e volume em tudo, juntar o que já foi escolhido, transcrever só
   as janelas candidatas (com 60 a 90 s de folga) e só então pedir ao Claude.
5. 🟦 Estrutura: abre num dos melhores momentos; blocos por jogo em ordem do ano; até 2 blocos temáticos fora da ordem;
   termina no auge, com agradecimento curto e o outro. De 30 a 60 min para começar. Número na tela só se for real.
6. 🟦 Uma live nunca entra duas vezes com trecho sobreposto.
7. 🟦 Revisão feita para quebrar, por quem não escreveu o código: 24 defeitos achados e consertados, cada um com o seu teste
   (`test_palavras_no_video.py`, `test_azares.py`, `test_portas.py`, `test_efeitos_video.py`). Primeira leva: emendas que cortavam
   palavra, som de zona proibida, cena repetida, som fora do tempo quando a gravação falha, vídeo trocado com o mesmo nome.
   Segunda: dois episódios com o mesmo número, episódio que ficou de fora em silêncio, parte estragada por queda de energia, zoom
   leve que acabava num tranco, memória da música, ponte e motor local abertos demais, nome da pessoa no relato de bug.
   Mais um, achado depois ao medir o episódio da Fase 4: a mistura de dois sons perdia o fim da fala (0,13 s no Short).
   O revisor também tentou e **não** quebrou: volume sempre em −14,0 LUFS (pico de −11,3 a −6,5 dBTP); textos dentro da tela em
   640x360, 640x480, 720p e 1080p; 275 anos inventados com capítulos válidos; 60 lives geradas de verdade (25 min 35 s, som e
   imagem de −6 a 0 ms); desligar no meio, JSON e banco estragados e disco cheio.
- **Pronta quando:** a série e a retrospectiva saem de ponta a ponta sem intro, despedida ou outro no meio, sem palavra
  cortada, em −14 LUFS e com capítulos válidos; o dono escolheu a duração, assistiu e aprovou.

### Fase 2 · Ouvidos e olhos (detector na 1.21.0, resto na 1.22.0) 🟦
🟦 **Detector pronto no código e ligado na análise da live** (`autoedit/eventos.py`). **Falta o dono:** marcar 30 a 60 min de uma
live ouvindo (uma linha por acontecimento, `tempo;tipo`) e rodar `python testes/medir_eventos.py real <pasta do projeto>
--gabarito marcas.txt`. É isso que decide os limiares. Choro e comemoração ficam desligados até ter com o que medir.

O que a fase pede e como está:
- 🟦 risada, grito e susto (`autoedit/eventos.py` → `analise\eventos.json`) e a voz do dono contra a média dela mesma;
- 🟦 marcador do dono durante a live, o sinal de maior peso (`autoedit/marcador.py`): capítulos do OBS, `<vídeo>.marcas.txt` ou
  hora do relógio. O "Juntar partes" leva as marcas junto;
- 🟦 passo a passo do OBS com o microfone em faixa separada (`docs/GRAVAR NO OBS.md`) e o detector usando essa faixa;
- 🟦 codificador da Intel (`nucleo/codificador.py`): só entra depois de medido no PC do dono (botão em Configurações);
- 🟦 chat da live: a análise (`autoedit/chat_da_live.py`) e a coleta (Fase 5, item 8);
- 🟦 várias vozes ao mesmo tempo (`autoedit/vozes.py`) e olhar a tela (`autoedit/olhar_tela.py`: o acontecimento é visível? dá
  para entender no celular? onde está a ação?);
- 🟦 usar as marcas do detector, do marcador e do chat: 🟦 série, retrospectiva e versão Melhores momentos (`autoedit/pistas.py`:
  todo ponto que o dono marcou vira momento); 🟦 Shorts (escolha nova da Fase 3); 🟦 episódio (Fase 4: leitura e efeitos).
- **Pronta quando:** `eventos.json` sai para uma live de 3 h em poucos minutos, com o acerto medido no kit ouro, e série,
  Shorts e episódio leem dele.

### Fase 3 · Shorts engraçados de verdade (1.22.0) 🟦
🟦 **Prontos no código:** a **escolha** com nota de 0 a 100, a prova, os vetos e o juiz (`shorts/escolha.py` conduz os passos), a
janela "Ver os trechos e as notas" com "trocar por outro trecho" (`interface_web/escolha.py`), a ordem de publicação (no máximo 2
seguidos do mesmo jogo, dias vazios, estoque), o painel dos efeitos e os sons do Studio para o dono aprovar.
🟦 Também prontos: a **montagem** (texto na área que o celular mostra, abertura, enquadramento por corte, final) e olhar a tela.
🟦 Revisada por quem não escreveu: 17 defeitos, todos consertados (`testes/test_shorts_revisao.py`).
**Falta o dono:** marcar o kit ouro e rodar `python -m shorts.calibrar`, que diz se a nota nova separa bom de ruim melhor que a
antiga e onde a linha de 65 deve ficar.
Candidatos de várias fontes, nota de 0 a 100 com a frase da piada como prova, vetos, juiz separado que compara de dois em
dois nas duas ordens, no máximo 2 Shorts seguidos do mesmo jogo. Montagem: quadro 0 com ação, abrir direto ou com gancho
curto que não entrega a piada, texto de 3 a 7 palavras no começo, enquadramento por corte, 1 ou 2 efeitos, −14 LUFS.
Preserva o que o dono editou. A revisão mostra nota, motivo, vetados e "trocar por outro candidato".
Dividida em três partes: **escolha** (`shorts/candidatos.py`, `avaliar.py`, `juiz.py`), **montagem** (`shorts/plano_visual.py`,
`montagem.py`) e **telas, ponte e ordem de publicação**. O `cortes.json` passa para a versão 4: só campos novos e opcionais.
- **Pronta quando:** no teste cego o dono prefere o novo na maioria, nenhum Short sai com piada cortada e o kit ouro
  separa bom de ruim melhor que a nota antiga.

### Fase 4 · Episódio com cara de programa de TV (1.23.0) 🟨
Tirar o tempo morto e manter a história. Pronto no código e revisado por um ajudante que tentou quebrar (13 defeitos, consertados):
1. 🟦 Papel de cada trecho e a regra dura: desfecho não entra sem a preparação dele (`autoedit/papeis.py`).
2. 🟦 Conversa não é silêncio: fica por padrão. Antes de gerar, a tela **Revisar o episódio** mostra "conversas que vão sair" com o
   total de minutos (`videos_longos/revisao_episodio.py`, `interface_web/episodio.py`).
3. 🟦 Corte de pausa com as regras de sempre (3 a 4 s sem fala **e** sem ação); dentro de uma conversa, só a partir de 5 s.
4. 🟦 Silêncio protegido: cena, chefe chegando, terror, furtividade, quebra-cabeça e os segundos antes de um estouro.
5. 🟦 Costura (`videos_longos/costura.py` faz as contas, `pecas_episodio.py` desenha): cartões, som que atravessa a emenda, montagem de
   tentativas com contador, fim de capítulo e recapitulação de até 30 s (`recapitulacao.py`).
6. 🟦 Aviso se a promessa do título passa de 30 s, se a introdução é comprida e se o episódio 1 não se explica sozinho.
7. 🟦 Poucos efeitos, com dois sinais de acordo. Vale também para a série e a retrospectiva (`dois_sinais.py`).
8. 🟦 Continua de onde parou e refaz só o pedaço que mudou.

**Revisão feita para quebrar:** 38 episódios gerados de verdade com lives inventadas (4.547 palavras) e 458 edições sorteadas, comparando
o que a tela promete com o que o vídeo tem. Em 28 a tela prometia o que não saía (duração, efeito ou contador nos últimos segundos,
cartão junto da recapitulação). Também: outro trocado que não entrava, vídeo do episódio anterior trocado, recapitulação refeita à toa,
introdução que saía sem aviso, imagem 2 quadros atrasada no trecho acelerado. Cada um tem teste.

**Falta o dono:** gerar 10 minutos de uma live de verdade do jeito antigo e do novo (Configurações > Qualidade) e dizer qual prefere;
abrir "Revisar o episódio" numa live com amigos e ver se a lista de conversas faz sentido.
**Deixado como está:** o editor de vídeo antigo (o do Studio de antes) não conta os cortes do Claude na duração dele.
- **Pronta quando:** quem não viu a live entende o episódio, o dono aprova o antes e depois de 10 min e nenhuma conversa
  boa some sem aviso.

### Fase 5 · Studio ligado ao canal (1.24.0) 🟨
1. 🟦 Login do Google no PC do dono, só leitura, com a chave dele (`app/canal/login.py`, `cofre.py`; guia `docs/LIGAR O CANAL.html`).
2. 🟦 Coleta: vídeos, números de 3, 7 e 28 dias, curva de retenção, origem do público e cliques na thumb (`python -m canal.coletar`).
3. 🟦 Retenção em cima dos cortes: onde saíram, o que pularam e o que mais viram, e o que passava ali (`retencao.py`, `partes.py`).
4. 🟦 Tela **Canal**: o que fazer hoje, os vídeos comparados com a mediana dos parecidos e a janela de cada vídeo.
5. 🟦 Aprendizado lento com desfazer (Shorts, série e episódio), no lugar do pedido manual de retenção da série (`canal/aprender.py`).
6. 🟦 Envio pela API, sempre privado e com horário, thumb e playlist junto; o jeito de hoje (Claude no navegador) continua. O que a API
   não faz (tela final, Testar e Comparar) virou lista com pedido ao Claude (`publicacao/acabamento.py`).
7. 🟦 Títulos, revisor de descrição, thumbs para episódio e live, pacote da live, correção em lote com a aprovação do dono.
8. 🟦 Coleta do chat da live (`canal/chat.py`), desligada até o dono ligar. Nunca vista numa live de verdade.

**Falta o dono:** criar a chave no Google pelo guia e ligar o canal; responder à pergunta 5; aprovar **um** envio privado de teste.
- **Pronta quando:** a retenção de um vídeo real aparece em cima dos cortes, um envio privado de teste deu certo e a tela
  Canal diz o próximo passo.

### Fase 6 · Escolher jogo e tema com dados (1.25.0) 🟦
Pronta no código (`canal/jogos.py`, janela "Que jogo gravar" na tela Canal): nota de 0 a 100 com pesos que dá para mudar,
entrada manual, previsão guardada e comparada em 28 dias. **Falta o dono:** usar com os próximos jogos; a nota só mostra se acerta
com 6 resultados.
APIs conferidas em 23/12/2026: `search.list` do YouTube tem 100 pedidos por dia, mas os termos proíbem métrica derivada (D41); a
Twitch pede cadastro de app e chave do dono; a Steam aceita 100 mil pedidos por dia com chave. Por isso, D56.

### Fase 7 · "Pronto para publicar?" (1.25.0) 🟦
Pronta no código (`publicacao/conferencia.py`, quadro em Revisar antes de publicar; a live tem a lista dela em Preparar a live).
**Falta o dono:** usar num vídeo de verdade e dizer o que apitou à toa.
Uma tela só para os cinco produtos, estendendo `revisao_serie.checklist`: parte técnica bloqueia; edição e política avisam
e explicam, sem prometer que o YouTube vai aprovar.

---

## 6. Decisões tomadas

| # | Decisão | Por quê |
|---|---|---|
| D1 | Uma branch só, com commits separados por etapa, em vez de uma branch por fase | esta sessão só pode mandar para a branch dela; a separação por versão fica no `CHANGELOG.md` |
| D2 | `app/versao.py` continua em 1.20.0 até o "pode lançar" | mudar o número na `main` publica o instalador sozinho |
| D3 | Detector de sons: CED-tiny (versão `int8`, 6 MB) pelo `sherpa-onnx` que já vem no app; o PC baixa o modelo da página oficial, como já faz com os modelos de voz | é rápido no processador e não aumenta o instalador |
| D4 | Contrato da API do YouTube tirado do documento de descoberta oficial do Google (revisão de 21/12/2026) | as páginas da documentação não abrem no ambiente do Claude; o documento de descoberta é a mesma fonte, em formato de máquina |
| D5 | Qualidade de codificador medida por SSIM; VMAF só se o ffmpeg do PC tiver | o ffmpeg daqui não traz o VMAF |
| D6 | Zoom com o filtro `perspective`, ligado só na janela do efeito; na cartela, o `zoompan` com a imagem 2x maior | medido: solavanco de 0,09 px contra 0,98 px do 2x, e gasta menos na peça inteira (2,9 s contra 3,6 s de processador em 10 s de vídeo com 2 s de zoom) |
| D7 | Vídeo relacionado: pedido na hora de agendar quando o longo já está no ar; senão, vira pendência e um segundo pedido curto, só com os Shorts que o dono marcar | o YouTube só aceita vídeo público ou não listado nesse campo |
| D8 | Zoom no jogo não mexe na câmera: ela fica parada e inteira | na folha de quadros o rosto saía cortado ao meio na beirada da tela |
| D9 | Cor dos efeitos só com filtro YUV, e vinheta clara em volta do foco | os filtros de RGB mudavam a peça inteira (até 25 em 255 fora do efeito) e a vinheta comum apagava a câmera do canto |
| D10 | Série: 6 min por hora jogada, piso de 60 min, duas partes a partir de 150 min, momento de até 120 s, limite de momentos por episódio calculado pelo tamanho dele | ponto de partida do pedido (5 a 7 min por hora); tudo muda em Configurações |
| D11 | Versão curta para comparar = a regra da 1.20.0 (2 min por hora, piso de 20 min), tirada do mesmo roteiro | o dono compara só a duração, e as peças iguais não são renderizadas de novo |
| D12 | Bloco abre com o **primeiro** momento de nota 8 ou mais, e não com o mais forte | com mais momentos por episódio, o mais forte (a vitória) aparecia antes das tentativas e contava o fim |
| D13 | Momento leve = não avança a história **e** nota abaixo de 8; no máximo 1 a cada 4 do bloco | antes só cabia 1 por episódio, e a melhor piada do dia podia ficar de fora |
| D14 | A retrospectiva é um projeto de série com `modo: retrospectiva`, e não um motor separado | tudo o que melhora a série melhora a retrospectiva de graça |
| D15 | Data de live que o Studio não tem certeza (só a do arquivo) não vira "mês" na tela até o dono confirmar | uma etiqueta errada é pior que nenhuma |
| D16 | A retrospectiva abre direto num dos melhores momentos, sem apresentação antes | é o que o pedido manda; a regra "sem gancho, mantém a introdução" vale para o episódio, e uma retrospectiva não tem introdução de episódio |
| D17 | Marca feita durante a live: quem marca aperta **depois** do acontecimento, então a marca aponta para trás | é a reação natural; o tamanho da janela muda em `marcador_*` |
| D18 | Placa Intel só depois de medida no PC do dono, com SSIM, tamanho e tempo; sem medição, fica o x264 | aqui não há placa Intel para testar, e trocar no escuro pode piorar a imagem |
| D19 | Escolha do Short: um pedido acha os candidatos, outro dá a nota, outro (o juiz) compara sem ver as notas, e só os aprovados ganham texto | quem achou não dá a própria nota; e escrever título e legenda para 40 candidatos seria gasto à toa |
| D20 | Ao escolher de novo, os Shorts já gerados, editados ou publicados ficam no número deles | o número é a posição no `cortes.json`: mudar bagunçaria a legenda e a edição do dono |
| D21 | Emenda sem espaço antes da próxima fala, de uma zona ou do momento seguinte vira corte seco | cortar uma palavra é pior que perder a passagem suave |
| D22 | Som que falta na gravação vira silêncio, em vez de ser emendado | emendar adianta tudo dali em diante: corte, legenda e som |
| D23 | Vídeo trocado por outro com o mesmo nome é transcrito de novo (compara o tamanho do arquivo) | custa alguns minutos e evita vídeo com fala e legenda de outro |
| D24 | A fila já agendada não muda de dia; só os Shorts novos são intercalados | o dono já confirmou aqueles dias, e mexer em agendamento do YouTube pede o "sim" dele |
| D25 | Som criado pelo Studio tem que ter força acima de 300 Hz | o "impacto" da receita vivia em 46 Hz: alto-falante de celular não toca, e Short se assiste no celular |
| D26 | Aprovar som e mudar efeito só na tela, nunca pela ponte de automação | o pedido é que o dono ouça e aprove um por um |
| D27 | A ponte só faz o que está na tabela do manual (lista do que pode, e não do que é proibido) | botão novo na tela entrava sozinho na ponte, e ela podia postar nas redes sem ninguém confirmar |
| D28 | O motor das telas confere de onde o pedido veio, sem senha | uma senha no endereço mexeria em como a janela abre, e isso não dá para testar sem Windows aqui |
| D29 | Zoom forte acaba em corte seco; só o leve volta macio | no forte, a saída seca dá o impacto; no leve, parecia erro |
| D30 | Dois vídeos com o mesmo número: parar e pedir para renomear | adivinhar a ordem poderia juntar a cena de um com o som do outro |
| D31 | O juiz dos Shorts responde "sim", "talvez" ou "não", e só o "não" nas duas ordens tira o trecho | só com sim ou não ele jogava fora metade dos bons (3 de 6 na live de teste) |
| D32 | Trecho reprovado não some: fica na janela, com o motivo, e o dono pode usar assim mesmo | a nota é uma opinião; quem manda é o dono |
| D33 | Trocar um Short acrescenta o trecho novo no fim da lista, e o antigo sai da fila de geração | o número do Short é a posição no `cortes.json` (ver D20) |
| D34 | A 1.21.0 fecha no commit `b09306b`: é dele que ela sai quando o dono escrever "pode lançar" | a branch segue recebendo a 1.22.0; assim o lançamento não precisa esperar por ela |
| D35 | A 1.23.0 já está nesta branch, junto com a 1.22.0, que ainda vai receber a montagem dos Shorts. O commit em que a 1.22.0 fecha, sem a 1.23.0, será anotado aqui | código parado só na máquina do Claude pode se perder; cada versão continua podendo sair separada |
| D36 | Corte do Claude que leva conversa entra **desligado**, como sugestão; cortes curtos demais para ter conversa (menos de 10 s de fala) saem normalmente | moderador reclamou que a edição "cortou toda a fofoca"; e perguntar por cada frase solta cansaria |
| D37 | As escolhas da revisão ficam no `edicao.json`, presas ao tempo da live, e "Manter" nunca cria trecho do editor | pôr um trecho do editor num projeto que não tem nenhum desligaria o corte de pausas do vídeo inteiro |
| D38 | Recapitulação só depois da introdução; episódio sem introdução fica sem ela, a não ser que o dono peça | na abertura ela viraria um trailer, e vídeo longo do canal não tem gancho |
| D39 | O fade do som encolhe até caber no silêncio que existe na emenda | perder a passagem suave é melhor que perder o fim de uma palavra |
| D40 | Na série, efeito precisa do som (ou da marca do dono); sem análise do som, nenhum efeito | "na dúvida, nenhum": o Claude só lê a transcrição e não sabe se a reação foi grande |
| D41 | Os números do YouTube são guardados como ele dá. Comparar com a mediana, apontar quedas e aprender com elas é "conta do Studio": aparece com esse nome e só depois de o dono escolher (`canal_contas`) | a política da API proíbe criar "métricas derivadas" sem permissão do YouTube ([regra](https://developers.google.com/youtube/terms/derived-metrics-policy)); o dono vê os números do próprio canal no próprio PC, mas quem decide se aceita o risco é ele. Dá para pedir a permissão pelo formulário de auditoria da API |
| D42 | O guia do Google Cloud manda escolher o público **Pessoal**, e deixa o Externo como reserva | o Pessoal não vence em 7 dias nem mostra a tela de "app não verificado"; no Externo, desde outubro de 2026 há relatos do botão "Publicar app" apagado. O passo a passo não foi aberto daqui (o site do Google não abre neste ambiente): os nomes vieram da ajuda do Google e de relatos |
| D43 | O Claude pode aparar a introdução do episódio, mas não tirar mais da metade. O dono tira o que quiser | regra do canal: o vídeo longo mantém a introdução. Proteger ela inteira traria de volta corte justo (espera, problema de som) |
| D44 | A nota dos Shorts só aprende a partir de 30 Shorts com 7 dias de números, confere de 20 em 20, muda um critério por vez (no máximo 10% do peso dele) e só com chance de acaso de até 5% | medido com público inventado (seção 7): com 20 Shorts e régua mais frouxa, metade das sugestões certas viria junto com quase o mesmo tanto de erradas. É o "20 a 30 vídeos" do pedido, no lado seguro |
| D45 | Desligar o canal apaga também as contas feitas em cima dos números (`aprendido.json`). Ficam as notas do Studio, o que o dono digitou e os pesos que ele aceitou | conta em cima de dado do YouTube segue a regra do dado. Ligando de novo, o Studio refaz |
| D46 | Envio direto: o vídeo sobe privado e SEM data; a data é o último passo. Vem desligado e exige um envio de teste. Pela ponte, só com `confirmado_pela_pessoa` | com data já passada o YouTube publica na hora, sem dar erro. Testado só com um Google de mentira: falta o envio privado de teste no canal, com o sim do dono |
| D47 | Na revisão do episódio, a ponta de corte que o dono decidiu fica marcada (`justo`) e não anda mais até 2 s atrás de uma pausa | o que ele tirava voltava em parte, e o que ele mantinha podia sair com uma palavra partida |
| D48 | A comparação do final do Short (seco × INSCREVA-SE) espera 30 Shorts com 7 dias e pelo menos 10 de cada; enquanto o dono não decide, a sugestão de peso da nota espera | um teste por vez: mudar as duas coisas juntas não diria qual ajudou |

| D49 | O título sugerido precisa de uma prova: de 4 a 15 palavras ditas no vídeo. O da live, que ainda não aconteceu, só pode usar o que o dono escreveu | título honesto é regra do canal; assim o código confere, sem depender da opinião do Claude |
| D50 | Palavrão no título e título repetido pedem um "publicar assim mesmo"; os outros avisos do revisor só aparecem | esses dois custam anúncio e clique. Quem decide continua sendo o dono |
| D51 | A correção das descrições antigas troca só erros de uma lista fixa e põe o link do próximo episódio. Reescrever fica com o dono | mexe em vídeo que já está no ar: só entra o que dá para mostrar inteiro na tela antes do sim |

| D52 | Do chat ficam só a hora, um código sorteado por live e se a mensagem era risada. Faz parte das contas do Studio e vem desligado | a conta dos picos não precisa de nome nem texto, e são dados de outras pessoas |

| D53 | O limite de "já publicado" (50%) vale só entre vídeos do mesmo formato | todo Short sai de uma live que também vira episódio: contar isso pediria motivo sempre |
| D55 | As versões 1.22.0 a 1.25.0 ficaram misturadas nos commits desta branch e saem juntas, como 1.25.0, depois da 1.21.0. Muda a D35 | os consertos de uma mexem em arquivos da outra; separar agora traria mais risco que ganho |
| D56 | A nota do jogo usa só respostas de gente, com botões que abrem os lugares de pesquisa. Nenhuma API entra na conta | os termos do YouTube (D41), e chave a mais para o dono cuidar, na fase menos urgente |
| D57 | Tela preta de até 3 s e imagem parada de até 10 s, longe das emendas, só avisam | o próprio jogo faz isso (carregar, morrer, menu); sem vídeo real não dá para medir com que frequência |
| D54 | "Pronto para publicar?" nunca trava de vez: o que está errado pede "Publicar assim mesmo" | a medida pode errar (menu parado, tiro que parece clarão), e quem decide é o dono |
| D58 | A edição automática guarda o que já estava na pasta e não edita. O dono pede uma por uma | ligar o modo não pode gastar o plano do Claude com todas as lives antigas |
| D59 | Limite do Claude, login, disco cheio e HD desligado esperam sem contar como erro | não são defeito do vídeo: marcar "precisa de você" faria o dono clicar por nada |
| D60 | Todo passo automático roda sem ninguém para responder: pergunta do programa recebe "sem resposta" na hora | "Gerar assim mesmo?" de madrugada prenderia a fila para sempre |
| D61 | No corretor, conserto que empata também é desfeito | sem prova de que melhorou, vale a versão que já tinha passado na conferência |
| D62 | Trecho parado do episódio só sai quando a conta (sem fala, reação nem ação) concorda. Só o Claude achar não basta | cena calma pode ser de propósito, e cortar conversa é o erro que mais incomoda o dono |
| D63 | Se o próprio corretor falhar, o vídeo segue como estava, sem chamar o dono | ele é uma ajuda: não pode impedir um vídeo bom de sair |
| D64 | Os episódios de uma live são consertados um por vez | dividem o mesmo `edicao.json`: voltar um apagaria o conserto do outro |
| D65 | Uma técnica de referência só conta se a medida e o Claude concordam na mesma hora, e o número é sempre o da medida | o Claude pode errar ou ser enganado pelo que está escrito no vídeo; o número não |
| D66 | Sem os testes ligados, todas as técnicas das referências entram. Com eles, só as sorteadas (até 3) e as já aprovadas | sem o canal ligado não há como medir, e usar tudo durante o teste misturaria os efeitos |
| D67 | O teste olha os números só com 20, 40 e 60 Shorts, e só aprova com 40 ou 60 | olhar todo dia aprovava por azar 8,3% das técnicas que não fazem nada; assim são 3,7% |
| D68 | As técnicas são testadas juntas com o peso da nota e com o final do Short. Exceção: a conta do peso não conclui se uma técnica foi aprovada no meio dela | simulado: a nota passa de 4,4% para 5,3% de erro e o final de 5,5% para 5,7%; já a técnica aprovada no meio levava a conta do peso a 17% |
| D69 | No vídeo longo, só as duas técnicas ligadas a um tipo de trecho (conversa e contexto) são julgadas pelo público | as outras estão no vídeo inteiro: não existe um ponto da curva para olhar |
| D70 | Descartar Shorts só tira uma técnica com 5 descartes ou mais e o triplo do que acontece sem ela | descartar é sinal fraco: pode ser só um corte ruim |
| D71 | Episódio de série: o Studio começa só marcando saída, espera e farm. Cortar sozinho só com o sim do dono, depois de 10 respostas e 95% de "Certo" | vídeo montado prova que funciona, não que acerta |
| D72 | Uma saída precisa de 2 de 3 sinais (aviso na fala, ninguém na câmera, jogo parado). Um só vira sugestão | cada sinal sozinho erra: calar, levantar e pausar acontecem jogando |
| D73 | Na dúvida sobre o que a foto mostra, é jogo; na borda entre jogo e espera, fica com o jogo | perder jogo é o pior erro |
| D74 | "Doido" nunca é lembrado pela série: precisa ser pedido em cada vídeo | é para vídeo raro |
| D75 | Meme sem lugar livre não entra; com fala por cima, entra mudo | a fala vale mais que o meme |
| D76 | Aprender a cortar menos: 2 devoluções na mesma série. Cortar mais: 5 cortes à mão em 3 episódios | devolver é queixa clara; cortar à mão pode ser só daquele vídeo |

---

## 7. Medições (antes e depois)

*(cada etapa acrescenta a sua linha)*

| Etapa | Antes | Depois | Como medi | O que não foi conferido |
|---|---|---|---|---|
| Zoom: maior solavanco de um ponto parado, em 1080p, aproximando 10% em 3 s | 3,02 px, e voltava 1,30 px | 0,09 px, nunca volta | `testes/medir_zoom.py` (tem um teste automático que barra se passar de 0,3 px) | ver num vídeo de jogo de verdade; tempo no PC do canal |
| Zoom na cartela de troca de episódio | 3,02 px | 0,98 px, nunca volta | o mesmo | o mesmo |
| Duração da série, com material bom de sobra (momentos sorteados, 5 tamanhos de série) | 2,8% a 4,1% do tempo jogado: 20 min para 10 h, 56 min para 30 h | 9,1% a 9,7%: 54 min para 10 h, 163 min (em 2 partes) para 30 h; nenhum momento abaixo da nota 7 | sorteio repetível: 8 candidatos por hora na conta antiga, 17 na nova; e teste automático `testes/test_1_21_0.py` | se o Claude acha mesmo 14 a 20 momentos bons por hora numa série real; se o vídeo mais longo segura quem assiste |
| Nota média dos momentos da série (mesmo sorteio) | 8,42 a 8,59 | 8,07 a 8,18 | o mesmo | **ficou um pouco menor**, como era de esperar num vídeo mais longo: por isso existe a versão curta |
| Risada achada no som da live (não existia) | — | acha 67% a 70%; com a risada 10 dB acima do jogo, 85% a 89%; com ela abaixo do jogo, 41% a 44%; alarme falso: 1 em 2,6 h | `testes/medir_eventos.py misturas`: 40 risadas diferentes em cima de sons de jogo, em duas rodadas | live real; risada de personagem do jogo conta como risada |
| Grito achado (não existia) | — | 20% no geral: 91% com o jogo baixo e a voz pouco comprimida, 35% com o jogo no volume da voz, 0% com o jogo mais alto; 5 alarmes falsos em 6,7 h | o mesmo, com 863 frases gritadas por 10 atores | live real, com o microfone e o compressor do canal: **é o ponto mais fraco** |
| Silêncio, silêncio que estoura e susto (não existiam) | — | 200 de 200, 136 de 140 e 26 de 80; 2 alarmes falsos no estouro e 1 no susto, em 2 h | o mesmo, com 260 cenas montadas | live real |
| Tempo do detector | — | 40 s por hora de live (20 min em 13,3 s, 4 núcleos) | `testes/medir_eventos.py tempo` | o PC do canal |
| Marca da live depois de "Juntar partes" (recodificando) | caía em 3,0 s em vez de 9,0 s, ou sumia | no lugar certo nos dois modos | teste de ponta a ponta com duas partes de mentira | gravação real do OBS com capítulos |
| Retrospectiva: um jogo passa de 30% do vídeo? | (o motor antigo não controlava) | em 2.100 anos inventados, 2 passaram 1 a 2 pontos do teto | sorteio repetível com lives, jogos e notas inventadas | um ano de verdade |
| Ordem dos Shorts: mais de 2 seguidos do mesmo jogo | acontecia sempre que um projeto tinha 3 ou mais Shorts prontos | só quando não dá: no fim da fila, sempre a melhor ordem possível (300 filas sorteadas); com dias vazios no meio, 97,5% de 3.435 | comparado com a força bruta (todas as ordens possíveis) | — |
| Sons do Studio num alto-falante de celular (acima de 300 Hz) | — | todos a no máximo 14 dB do som inteiro; o mais fraco é o "Tensão grave" (−11 dB) | `testes/test_sons_e_painel.py` | **ninguém ouviu**: o dono aprova um por um |
| Emenda que corta uma palavra (400 emendas por linha, fala sorteada com pausas médias de 0,5, 1,0 e 1,8 s) | 43%, 37% e 27% | 0%, 0% e 0% | cada palavra vira um tom, e a medição é no `.mp4` pronto: `testes/test_palavras_no_video.py` | fala de verdade: o tempo de cada palavra vem do Whisper, que erra uns centésimos |
| Som de intro, papo ou despedida que passa na emenda | cerca de 0,25 s | nada | o mesmo teste, com zonas pintadas de vermelho | o mesmo |
| Mesma cena repetida em dois momentos vizinhos | 8% a 9% dos pares | nenhum | o mesmo, com momentos sorteados | — |
| Live que perdeu 1 s de som, ou em que o som começa 0,8 s depois da imagem | dali em diante a transcrição fica 0,8 a 1 s adiantada | erro de até 0,03 s | o mesmo | gravação real com falha |
| Som e imagem na série com fontes misturadas (25 a 60 FPS, 16:9 com 4:3, 48 com 44,1 kHz) | de −38 a +7 ms | de −17 a +2 ms | 64 pares de bip com clarão | — |
| Triagem do ano: tempo de escuta | (não existia: seria transcrever tudo) | 31 s por hora de live | 30 min de som com ruído, 4 núcleos | o PC do canal; o tempo do Whisper e do Claude ainda é estimativa |
| Triagem do ano: o que ela acha transcrevendo pouco (5 lives de 1 h, 30 acontecimentos, 10 deles grandes) | só pelo volume, transcrevendo 10%: 17% de todos e 30% dos grandes | transcrevendo 3%: 7% e 20%; 10%: 30% e 80%; 15%: 37% e 100% | risadas de verdade em cima de som de jogo | live real. **Momento bom sem risada, grito, marca sua, corte antigo ou chat não é visto** |
| Zoom leve: maior pulo de um quadro para o outro quando ele acaba, em 1080p | 48 px (tudo num quadro só) | 9 px por quadro, em 0,27 s | `testes/medir_zoom.py` (tem teste automático) | ver num vídeo de jogo de verdade |
| Música "o tempo todo": memória para fazer a trilha | 134 MB por minuto de vídeo (uns 5 GB em 40 min) | 0,28 GB em 10 min e 0,61 GB em 40 min | prova do revisor, rodada antes e depois | o PC do canal |
| Parte estragada por queda de energia (vazia, zerada ou pela metade) | o vídeo saía com a imagem parada no fim | só a parte estragada é refeita, e o vídeo sai igual | `test_palavras_no_video.py`, 5 jeitos de estragar | uma queda de energia de verdade no Windows |
| Fim da fala num Short de final seco com música, efeito sonoro ou bip | a voz parava 0,13 s antes da imagem | vai até o último quadro | um tom contínuo no lugar da voz, medido no `.mp4` pronto (`test_palavras_no_video.py`), 5 combinações | voz de verdade |
| Escolha dos Shorts, em 2 lives inventadas (29 e 26 min) com 6 momentos bons e 6 armadilhas cada | bons 6 de 6 e 6 de 6; armadilhas 0; o gancho mostrava o final em 4 de 6; o corte caía no meio de palavra em 4 de 6 e 2 de 6 | bons 6 de 6 e **5 de 6**; armadilhas 0; gancho com o final 0; corte no meio de palavra 0 | `testes/medir_escolha.py --sim`, com o Claude de verdade | **não prova que escolhe momentos melhores**: as lives são fáceis e inventadas. Falta o kit ouro e o teste cego |
| Nota do Short: separa bom de ruim? | de 8 a 10 para tudo | bons de 74 a 96, armadilhas de 24 a 68 (a de 68 caiu pelo veto); a mesma nota varia até 5 pontos entre rodadas | os mesmos 24 momentos plantados | Shorts de verdade (`python -m shorts.calibrar`) |
| Juiz dos Shorts | (não existia) | em 37 pares, discordou de si mesmo em 4 (11%); escolheu o primeiro da dupla em metade das vezes, então a ordem não pesa | as duas ordens de cada par, 4 rodadas | — |
| Preço da escolha nova (live de 29 min) | 1 pedido, 43 s | 5 pedidos, 69 s: de 1,6 a 2,5 vezes o custo | o mesmo | **ficou mais cara e mais lenta**; o passo de olhar a tela ainda não rodou |
| Episódio: som que some em cima do fim de uma palavra (25 lives sorteadas por linha, fala com pausas médias de 0,5, 1,0 e 1,8 s) | emendas comuns: 114 de 234 (49%), 26 de 64 (41%) e 3 de 10 (30%); fim de capítulo: 23 de 84 (27%), 12 de 84 (14%) e 6 de 100 (6%) | 0 em todas | conta em cima do plano, com o tempo de cada palavra; e `test_ponta_a_ponta_episodio.py` ouve o `.mp4` pronto | fala de verdade (o Whisper erra uns centésimos no tempo da palavra) |
| Episódio: o que o vídeo pronto toca contra o que o plano diz | — | som a 5–10 ms, imagem certa quadro a quadro, vídeo e som com a mesma duração (273,6 s) | episódio inventado com cartão, recapitulação, montagem, efeito e outro: cada palavra é um tom e a imagem mostra a hora | live real |
| Episódio: gerar de novo depois de mudar um cartão e um efeito | 33 s (tudo de novo) | 23,4 s: 18 de 23 pedaços aproveitados | o mesmo episódio | numa live de verdade o ganho deve ser maior: aqui o vídeo tem 4 minutos |
| Leitura dos papéis, numa live inventada de 34 min | (não existia) | 31 s, 1 pedido; achou os 3 pedaços de tempo morto, a conversa boa (interesse 9) e a sem graça (3), as 6 tentativas, a cena sem fala e a preparação de cada desfecho | o Claude de verdade contra o gabarito que eu escrevi | **1 live só, e fácil**; live dividida em partes não foi medida |
| Recapitulação, na mesma live inventada | falhou nas 2 tentativas: exigia clipe de 4 s ou mais, e 80 das 141 falas não cabiam (44 s gastos) | 1 pedido, 10 s: 4 falas em 15 s (o objetivo, a revelação, o desfecho e o gancho para hoje); as 141 falas cabem | o Claude de verdade | 1 live só; ninguém assistiu |
| Duração prevista do episódio (live com cortes do Claude e do editor) | 31:44 | 21:08; o vídeo sai com 21:22 por causa dos cartões e da recapitulação | live inventada | — |
| Tela "Revisar o episódio" numa live de 9 h | (não existia) | abre em uns 0,2 s e cada mudança leva 0,1 s | live inventada, só as contas | o PC do canal |
| Retenção: acha a queda? (público inventado, de 60 a 150 vídeos por número; queda de 5%, 10% e 20% de quem assistia) | (não existia: o dono copiava a curva olhando) | 2.500 views: 100%, 100% e 100%; 1.000: 100%, 100% e 100%; 300: 53%, 91% e 100%; 120: 22%, 56% e 97% | curva sorteada pessoa por pessoa, com queda, trecho pulado e pico escondidos | **curva de verdade**: a do YouTube vem arredondada e com efeitos que eu não simulei |
| Retenção: alarme falso | — | de 0,17 a 0,67 por vídeo, conforme o número de views | o mesmo sorteio | o mesmo. Por isso a tela diz "pista", e nada muda sozinho por causa de um vídeo |
| Aprendizado da nota dos Shorts: sugere mudança sem motivo? (público inventado em que nenhum critério manda, 500 sorteios por linha) | (não existia) | em 5% das conferências com 30 Shorts e em 6% com 60. Num ano, conferir de 20 em 20 dá metade das sugestões à toa de conferir todo dia (0,32 contra 0,70 a cada 120 Shorts) | sorteio com notas que sobem juntas, duração, views e um Short que explode | Shorts de verdade |
| Aprendizado da nota dos Shorts: acha o critério que manda? | — | se ele explica um quarto do resultado: 16% das vezes com 30 Shorts e 50% com 60 (aponta outro em 8% e 5%); se explica metade: 45% e 89% (8% e 2%) | o mesmo | **com 30 Shorts ele quase sempre vai dizer "nada para mudar"**, mesmo havendo algo. É de propósito |
| Onde o público sai nos episódios: conclusão errada | (não existia) | em 1,5% das tabelas com 20 vídeos, 3% com 30 e 1,4% com 50; acha um tipo de trecho que espanta 2,5 vezes mais em 42%, 66% e 92%, e 4 vezes mais em 93%, 99% e 100% | 1.500 canais sorteados por linha | episódios de verdade |
| Pedidos que o Studio faz ao YouTube | — | 171 pedidos conferidos contra os documentos oficiais da API, nenhum fora do contrato | Google de mentira + documentos de descoberta de 21/12/2026 | uma conta de verdade |
| Títulos sugeridos (dados inventados, 1 pedido de cada) | (não existia) | vídeo longo: 5 de 5 com prova, em 8 s; live: 5 de 5 com o jogo, em 6 s | pedido de verdade ao Claude | um vídeo real do canal: se os títulos fazem clicar, só os números dizem |
| Rosto cortado no zoom do jogo | cortado ao meio na beirada | inteiro e parado | folha de quadros dos 12 efeitos, que eu olhei (imagem desenhada, câmera colada e com margem) | câmera recortada, sem fundo: pode aparecer o retângulo em volta |
| Olhar a tela (imagens inventadas, 12 momentos) | erro médio de 0,4% da tela no foco; 12 de 12 em "aparece?" e 4 de 4 em "dá para ver no celular?"; 20 a 27 s por pedido. Num jogo de verdade o erro deve ser maior |
| Vozes juntas (gravações públicas misturadas) | de 21,7 s juntas achou 16,3 s; com jogo na mesma altura, 10,2 s; só som de jogo, 0. De 2 a 4 s por minuto ouvido |

---

## 8. Riscos e o que ainda não se sabe

- **Vídeo real:** nada foi testado com live de verdade, no Windows nem na Intel Iris. A amostra de testes não tem risada nem
  jogo de verdade: serve para achar erro, não para dizer que ficou bom.
- **Licença do modelo de sons:** as páginas do modelo dizem Apache-2.0, um terceiro cita CC-BY-4.0 para os pesos originais, e o
  código do projeto original é GPL-3.0. O Studio não usa esse código nem distribui o modelo (cada PC baixa da página oficial).
  Conferido em 24/12/2026: a página oficial do modelo (`huggingface.co/mispeech/ced-tiny`) diz **Apache-2.0**, que permite usar até
  em vídeo com ganho. O crédito aos autores fica na documentação.
- **YouTube:** vídeo relacionado, tela final e Testar e Comparar não existem na API (conferido no documento de descoberta):
  seguem pelo Claude no navegador. Regra do YouTube muda: conferir de novo antes de cada versão que publica.
- **Vídeo relacionado:** o pedido ainda não foi usado no YouTube Studio de verdade. Falta ver se o campo aparece na tela de envio
  ou só depois de salvar, e se o canal tem os "recursos avançados" que ele exige. Se não der, o Claude anota "falta" e o Short
  continua na lista.
- **Dados do canal:** a política do YouTube manda renovar ou apagar em 30 dias o que não é estatística e conferir a cada 30
  dias se a autorização continua. O Studio faz isso sozinho (`app/canal/guarda.py`). As contas em cima dos números dependem da
  escolha do dono (D41).
- **Login do Google:** nunca foi feito com uma conta de verdade. Os endereços e nomes do guia podem ter mudado: se algum passo não
  bater, o dono manda uma foto da tela (sem a chave) e o guia é corrigido.
- **Menores de idade nos vídeos:** se aparecer criança ou adolescente, parar e pedir para o dono conferir a regra atual no
  Brasil.

### Medidas de sucesso
- **Shorts:** o dono prefere o novo em teste cego; "assistiu" acima de 70% (alerta abaixo de 60%) e, depois de uns 30
  Shorts, a mediana do próprio canal; zero piada cortada.
- **Série e retrospectiva:** nenhum segundo de zona proibida, nenhuma palavra cortada, −14 ± 1 LUFS, duração escolhida pelo
  dono.
- **Episódio:** retenção aos 30 s e tempo médio assistido, comparados com vídeos do mesmo formato e da mesma idade.
- **Publicação:** nenhum Short sem vídeo relacionado e nenhuma descrição com erro de português.

---

## 9. Próximo passo

**A 1.21.0 foi para a `main` em 24/12/2026**, com o "sim" do dono (Fase 0, detector, zoom, vídeo relacionado, série na duração
certa, retrospectiva, banco e triagem, marcador, OBS e Intel). Falta o dono, no PC do canal:
1. gerar uma série de verdade nas duas durações e escolher assistindo;
2. criar a retrospectiva de 2026, conferir data e jogo das lives, revisar, assistir e aprovar.

**A 1.25.0 foi para a `main` em 24/12/2026** (junta 1.22.0 a 1.25.0, D55), com o "pode lançar" do dono e as diretrizes novas aprovadas.
Falta o dono usar de verdade: o antes e depois de 10 minutos de um episódio, o teste cego dos Shorts, o kit ouro, ligar o canal com um
envio privado de teste, "Pronto para publicar?" em 3 ou 4 vídeos (dizer o que apitou à toa) e "Que jogo gravar".

**Ideias guardadas:** separar os melhores pedaços de cada live antes de apagar o vídeo original, para a retrospectiva do ano seguinte
não depender de guardar tudo.
