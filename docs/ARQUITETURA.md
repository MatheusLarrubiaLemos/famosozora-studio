# Arquitetura do FamosoZora Studio (mapa detalhado para o Claude)

Este arquivo é a parte grande da "memória" do projeto. Ele saiu do `CLAUDE.md` para que o Claude não precise ler
tudo em toda conversa: o `CLAUDE.md` tem as regras e um índice; aqui fica o detalhe de cada parte.
Atualize este arquivo quando mudar algo importante na estrutura.

## Onde cada coisa é gravada
- **`DADOS_APP`** = `%LOCALAPPDATA%\FamosoZora Studio`: `ajustes.json` (pasta de trabalho, última tela, playlists,
  `series` e `ultima_serie`...),
  `logs\studio.log` (`nucleo/registro.py`), `temp\` (trechos para ouvir, instalador baixado), `bugs\` (cópia dos
  relatos), `modelos\falantes\` (modelos de voz), `modelos\sons\` (o modelo que reconhece risada e grito),
  `gpu\` (bibliotecas NVIDIA do app instalado), `marcar_camera\`,
  `ultimo_video_juntado.txt` (o "Juntar vídeos" anota o vídeo criado; o Transcrever abre na pasta dele).
  No instalado também `configuracoes\`, `musicas\`, `efeitos\` (o que for acrescentado neste PC).
- **Configurações do canal**: no modo dev = `app/padrao/` (vai para o GitHub); no instalado = as de `padrao` + as
  deste PC por cima (`PASTA_CONFIG`). Arquivos: `config.json`, `pessoas.json`, `vocabulario.txt`,
  `correcoes.txt`, `censura.txt`. `carregar_config()` = padrões no código + `padrao/config.json` + o deste PC.
- **Pasta de trabalho** (`PASTA_CANAL`, escolhida no Studio; padrão `Documentos\FamosoZora`, descartável):
  `videos\` (lives), `shorts\<projeto>\` (um por vídeo), `outro\` (final dos episódios), `publicar\` (pacotes para o
  Claude publicar), `configuracoes\` (`fila_publicacao.json`, `lote.json`, `videos_relacionados.json`),
  `perfis_series\<série>.json` (perfil
  de cada série dos melhores momentos de série; `_padrao.json` = o padrão do canal, opcional),
  `automacao\resultados\` (andamento dos melhores momentos de série para a ponte),
  `qualidade\<data>\` (comparações de antes e depois) e `configuracoes\kit_ouro.json` (Shorts marcados como bons e ruins).
- **Projeto** = `shorts\<nome_seguro(nome do vídeo)>\`: `projeto.json` (vídeo, duração, `limpo_em`,
  `link_video_completo`, `episodio_publicado`, `serie`), `transcricao.json` (segmentos com palavras `{i, f, p}`),
  `transcricao_para_claude.txt`, `legenda_video_completo.srt`, `cortes.json` (versão 4; `cortes_anterior.json`;
  cópias da migração `cortes.bak.json` e `cortes.v3.bak.json`), `prontos\` (`NN - título.mp4`, `publicacao.json`, `textos_para_postar.txt`, `antigos\`,
  `_gerando_NN.mp4` temporário), `legendas\NN_original.json` / `NN_editada.json` (com o trecho; as de outro trecho
  vão para `legendas\antigas`), `edicao_shorts\NN_sugestao.json` / `NN_edicao.json` / `NN_conferido.json` (o que o Studio viu no vídeo pronto), `falantes.json` (voz → pessoa
  por Short, com o trecho), `retranscricao_cache.json`, `falantes_cache.json`, `edicao.json` (vídeo longo,
  versão 3), `episodio\` (episódio, `episodio.json`, `textos_episodio.txt`, `_temp\`; live separada em episódios:
  `episodio\epK\` com os mesmos arquivos e `_temp\epK\`), `miniatura.png`.
- Todo JSON é gravado com `gravar_json` (arquivo `.<processo>.gravando`, espera o disco e troca: nunca fica pela metade, e
  tenta de novo por ~2 s se o Windows estiver segurando o arquivo; `trocar_arquivo` serve para outros arquivos). Nada de mídia é
  apagado de vez: vai para a Lixeira (`nucleo/limpeza.py`, que tenta de novo se o Windows estiver segurando o arquivo).

## Como as partes conversam
- **A tela** (`app/interface_web/`) roda os passos pesados como **processos separados**: `rodar_script("modulo", ...)`
  (com o Studio aberto: escondido, saída na tela Tarefa; sem ele: janela preta) (`python -m nucleo.transcrever`, `shorts.gerar_shorts`, `videos_longos.editar_episodio`...).
  Cada script usa `comum.rodar(main)` (erro → registro + código de saída 1; `--pausar` espera o ENTER).
- **Transcrição** (`nucleo/transcrever.transcrever_audio`, 1.15.1): vídeo com mais de ~30 min vai em blocos de
  `BLOCO_S` (30 min), cada um extraído com `extrair_audio(video, inicio, duracao)` e cortado no ponto mais quieto
  (`ponto_de_corte`); os tempos somam o início do bloco. Nunca mandar a live inteira de uma vez para o Whisper.
- **Som no tempo da imagem** (1.21.0): toda entrada de vídeo cujo som é lido, cortado ou medido passa por
  `nucleo/video.som_no_tempo(taxa)` (`aresample` com `async`: buraco na trilha e som que começa atrasado viram silêncio). Sem
  ele o ffmpeg cola o que sobrou, e dali em diante tudo fica adiantado. Comando novo com `-map 0:a` = usar também.
- **Misturar sons** (1.21.0): sempre com `nucleo/video.misturar(["[voz]", "[efeito]"], amostras)`, nunca `amix` solto (um teste
  procura): no mesmo comando que cuida da imagem, o `amix` perde 0,1 s do fim quando uma das entradas acaba.
- **Vídeo trocado com o mesmo nome** (1.21.0): o `projeto.json` guarda o `video_tamanho` de quando transcreveu.
  `preparar_fontes.trocou_o_video` compara (sem o tamanho, pela duração) e o `transcrever_se_falta` transcreve de novo; a triagem
  e o `serie_melhores.projeto_do_episodio` também usam. No render, tamanho e data dos vídeos entram na chave de cada peça.
- **Andamento com pesos** (1.15.1): `autoedit.base.usar_pesos(PESOS_LONGO)` faz o `progresso` escrever
  `| total xx%`; `nucleo/progresso.ler_linha` usa esse total em vez de contar as `[k/n]` como iguais.
  Versão leve (`autoedit/proxy.gerar_proxy`): tenta `gpu` (CUDA + `scale_cuda` + NVENC) → `nvenc` → `x264`.
- **Trabalho curto** vai numa linha separada com `acoes.rodar_funcao`. Nunca rodar ffmpeg/cópia de vídeo direto num botão.
- **Nada de janela solta**: as janelas são desenhadas por cima da tela (`Janelas`, `web/janelas.js`), uma de cada vez.
- **Atualização** (`nucleo/atualizacao.py` procura; `interface_web/abertura.py` avisa; `interface_web/programa.py` baixa, instala e
  fecha): ao abrir (instalado: Release; dev: `git pull`) e de hora em hora. O "Atualizar" pergunta se tem tarefa
  rodando.
- **Botão direito**: `web/programa.js` (todo menu ganha "🐞 Reportar bug" no fim).
- `subprocess` chamado a partir da tela (pythonw) precisa de `creationflags=CREATE_NO_WINDOW`, senão pisca uma
  janela preta (`nucleo/video.SEM_JANELA`).

## Design
- **Cores**: só as variáveis do começo do `interface_web/web/estilo.css`. Paleta cinza com um destaque laranja-fogo
  (`--destaque: #ff9f1c`, letra escura em cima). Emoji só em menu.
- **Etapas e números de cada projeto**: `nucleo/etapas.py` (cache por data+tamanho do arquivo; `info["etapas"]`,
  `info["numeros"]`, `info["numeros_longo"]`), desenhados pelo `web/telas.js`.
- **Andamento das tarefas** (`nucleo/progresso.py`): lê "[k/n] etapa xx%" e "falta ~HH:MM:SS" da saída; usado pelo Rodando agora.

## Shorts (detalhes)
- `shorts/gerar_shorts.py`: mede o corte, prepara a legenda (`legendas.py`: retranscrição com Whisper mais preciso
  só com placa NVIDIA, conferida com a original; alinha o texto do Claude no tempo das palavras), vozes
  (`falantes.py`, sherpa-onnx), música e efeitos (`audio_short.py`, `biblioteca.py`, edição em `edicao.py`),
  censura (`censura.py`) e monta o ffmpeg (`montagem.py`: abertura + corte + final com INSCREVA-SE ou seco, ducking).
  Enquanto um ffmpeg roda, a legenda do próximo já é preparada (um render por vez).
- **Tamanho (1.11.5)**: o Short PRONTO (gancho + corte + final) tem no máximo `shorts_duracao_maxima` (60 s); o
  pedido e o `validador` usam `shorts/duracao.py`; passou = `medir_corte` põe `velocidade` (até
  `shorts_velocidade_maxima`, 1.25) e `montagem` acelera tudo no fim (`setpts` + `atempo`). `m["total"]` = antes de
  acelerar (legenda/música usam), `m["total_final"]` = o arquivo.
- **Plano da montagem (1.22.0)**: `shorts/plano_visual.py` decide, sem ffmpeg, como cada Short é montado: gancho (1 a 2,5 s, acaba 0,2 s
  antes da virada e sem cortar palavra; senão, abre direto), texto do começo, enquadramento, foco, área de perto, efeitos
  (`efeitos_video.aprovar`, no máximo 2), palavras gritadas e final. `sinais_do_projeto` junta o que o projeto já tem; `montar` = o que o
  Studio decide (`plano` no `NN_sugestao.json`); `aplicar` põe por cima o que o dono mudou (`meu_plano` no `NN_edicao.json`: só as
  diferenças, com o trecho); `medir` = os tempos (`medir_corte` é casca dele); `enquadrar` = o que aparece em cada momento;
  `efeitos_no_short` = os efeitos já no quadro 9:16. O plano é decidido quando o Short é gerado do zero e não muda ao refazer só ele.
  Short gerado antes da 1.22.0 não tem plano e sai como era.
- **Telas da montagem**: `plano_visual.ler(pasta, n)` (None = Short sem plano) e `mudar(pasta, n, {...})` (não renderiza; `ValueError` = a
  frase para o dono). Na tela: aba Montagem de Revisar os Shorts (`legendas.montagem`). Depois de mudar, oferecer refazer: a data do `NN_edicao.json` sozinha não mostra que mudou.
- **Tempo do Short**: nunca somar na mão. `audio_short.short_do_video` e `video_do_short` usam o `corte` guardado: `{"inicio", "fim",
  "inicio_no_short", "total", "abertura", "internos": [[a, b]], "congela": [[quando, segundos]]}`, os dois últimos em segundos desde o
  começo do corte no vídeo original. Quando a montagem muda, `no_tempo_de_agora` leva cada som do dono para o mesmo momento do vídeo; o
  que ficou sem lugar vai para `fora_do_short` e volta sozinho.
- **Texto na tela**: todo texto respeita `shorts_area_segura`; a largura é medida no arquivo da fonte (`legendas.largura_do_texto`), quebra em
  duas linhas e só depois diminui a letra. A legenda desce até y 1180 com a câmera em cima e até 1300 com o jogo na tela toda;
  `posicao_legenda` diferente de 520 = vale a do dono.
- **Montagem no ffmpeg**: trocas de enquadramento e imagem parada contadas em quadros inteiros; o som sai inteiro num `.wav` (segunda saída) e
  `montagem.juntar_som` acerta o volume (`mixagem_longo.finalizar`) e junta, sem codificar a imagem de novo.
- **Conferência**: `montagem.julgar_comeco` olha o primeiro meio segundo do vídeo pronto; avisos, final usado e volume vão para o
  `NN_conferido.json`. **Medir**: `testes/medir_short.py` (vídeo inventado, volume, sincronia e quadros).
- `--so N` renderiza só o Short N (editor). O número do Short = posição do corte no `cortes.json`.
- **Escolha dos Shorts (1.22.0)**: `cortes_com_claude.gerar_cortes` → `escolha.py`, em passos: `material.py` (fala, sons,
  marcas, chat, série; sem `eventos.json`, roda o detector à parte), `candidatos.py` (sinais viram pontos; o Claude lê com as
  marcas; vaga reservada ao que só ele viu), `autoedit/olhar_tela.py` (se existir), `avaliar.py` (pontos, prova e vetos; quem
  soma é o código), `juiz.py` (pares vizinhos na nota, nas duas ordens, sem ver notas) e `texto_final.py` (só dos aprovados).
  `bordas_do_corte.py` acerta começo e fim. Nada passou = `"cortes": []`: nunca baixar a régua.
- **Arquivos da escolha** (`analise\`): `shorts_candidatos.json` (todos, com nota e motivo), `shorts_conversa.json` (respostas
  guardadas; salvou, começa do zero) e `shorts_sugeridos.json` (sugestões da série).
- **Número do Short = posição no `cortes.json`**: `salvar_cortes` deixa no lugar os que estão em `cortes.em_uso` e os
  `cortes.do_dono` (criados no editor ou escolhidos na janela; o teto de Shorts não tira esses). `situacao: "avaliar"` =
  sugestão da série esperando a nota, não vira Short. `cortes.ja_escolheu` diz se a etapa foi feita.
- **Janela da escolha**: `interface_web/escolha.py` (ações `escolha_ver`, `escolha_trocar`, `escolha_sugestoes`) +
  `web/escolha.{js,css}` (entra na classe `Janelas`). `cortes_com_claude.conferir_troca` recusa na hora; `trocar` põe o trecho
  no FIM da lista (n = 0: ninguém sai) e depois roda `gerar_shorts --so`. Na lista, `sem_corte` = o Claude leu e nada passou.
- **Não repetir trecho**: `escolha.ja_usado` compara o trecho e a virada, nos dois sentidos, com `trechos_usados` (publicado vale mesmo
  excluído do PC). A fila tem uma cópia (`fila_publicacao.copia.json`), usada quando ela estraga. **Cortes e geração não rodam juntos**:
  `acoes.MEXEM_NOS_CORTES` e `_cortes_parados`; por garantia, `gerar_shorts.mudou_no_meio` relê cada corte antes de renderizar.
- **Refazer do zero**: `gerar_shorts --so N --do-zero` (ação `renderizar_do_zero`) decide a montagem de novo (Short de antes da 1.22.0).
- **Conferir a nota com o kit ouro**: `shorts/calibrar.py`. **Medir o pedido**: `testes/medir_escolha.py`, com as lives
  inventadas de `testes/amostras_escolha/`.
- **Lote** (`shorts/lote.py`, telas em `interface_web/lote.py` + `web/lote.js`): vários vídeos; duas linhas ao
  mesmo tempo (linha 1: transcrever + Claude; linha 2: gerar Shorts), processos escondidos, estado em `lote.json`
  (retoma se o app fechar). O progresso vem lendo a saída (`[n/total]`, `xx%`).

## Claude no PC
- **Sem janela** (`nucleo/claude_local.py`): `claude -p --output-format json --tools "" --no-session-persistence`,
  pedido pela entrada do programa; tenta 3 vezes (login vencido = `ErroLogin`: para na hora, e a
  análise da live também para em vez de seguir sem o Claude); JSON errado = pede de novo uma vez; live longa = partes
  (`dividir_transcricao`) pedidas ao mesmo tempo (`pedir_partes`, 2 por padrão). Usado por
  `shorts/cortes_com_claude.py` e `videos_longos/edicao_com_claude.py`.
- **Publicar** (`publicacao/`): `rascunhos.py` (título, descrição, horário) → revisão (`interface_web/paginas.py`) →
  `fila.py` (status na fila/enviando/agendado/publicado/erro) → `pacote.py` (pasta em `publicar\` com o vídeo
  LIGADO por hard link ou copiado, thumb, `dados.txt`) → `claude_pc.py` (abre o Claude Code com `--chrome`
  no modelo de `modelo_postar`, ou
  copia o pedido para o Cowork). O Claude grava `resultado.json` no pacote; a tela Publicação confere a cada 4 s.
  "Limpar a lista" só marca `oculto`; "Apagar tudo" (1.15.0, `fila.apagar_tudo`) zera a fila e leva os pacotes
  (`pacote.pasta_segura`) para a Lixeira: some também da aba Reels e TikTok e libera os dias dos Shorts.
  `publicar\` = só `ENVIAR ESTES VIDEOS` (`pacote.pasta_enviar`, os vídeos do envio ligados, você arrasta todos; até a
  1.11.2 era `_para_enviar`) e `pacotes\` (`pasta_pacotes`: um pacote por vídeo + `pedido_*.txt`). O Claude Code abre a
  pasta de enviar com `explorer.exe` (liberado por `--allowedTools "Bash(explorer.exe:*)"`, antes do `--add-dir`).
  Horários sempre de Brasília (`horario.py`): Shorts às 12:00, um por dia. `ordem_shorts.py` (1.22.0) decide quem vai em cada
  dia quando vários ganham data juntos: intercala os jogos (`shorts_seguidos_do_jogo`, 2), contando a fila, preenche antes os
  dias vazios e conta o estoque. O jogo do projeto vem de `retrospectiva.jogo_da_live`.
- **Painel dos efeitos e sons do Studio (1.22.0)**: `interface_web/efeitos.py` + `web/efeitos.{js,css}`. O catálogo para a tela
  vem de `efeitos_video.para_tela/mudar/voltar_ao_padrao` (só `DA_TELA` pode mudar); a amostra é `nucleo/amostra_efeito.py`
  (processo separado; `<trabalho>\qualidade\efeitos\<tipo>.mp4`); os sons são `nucleo/pacote_sons.py` (receitas do ffmpeg em
  `SONS`, para ouvir em `DADOS_APP\sons_para_ouvir`, aprovados em `efeitos\<categoria>\studio_*.wav`, origem e licença em
  `efeitos\origem_dos_sons.json`). Ações que mudam começam com `config_`: a ponte não faz.
- **Série** (`publicacao/series.py`): `ajustes.json` guarda `series` (`{nome: {episodio, dia, hora, playlist}}`, dia
  0 = segunda) e `ultima_serie`. `rascunho_longo` aplica a série quando o `edicao.json` tem `"serie": true` ou o
  `projeto.json` já tem `serie`: "título - jogo - Ep. N" (`titulo_com_numero`), próximo dia fixo (`proximo_dia_fixo`) e a
  playlist da série. Na revisão, a linha SÉRIE (só no vídeo longo) e "Aplicar no título e na data"; no Confirmar,
  `series.lembrar` anota nos ajustes e no `projeto.json`.
- **Link do longo no Short**: sem `link_video_completo` e com o episódio gerado (e não publicado), o `{link}` do Short
  vira a marca `LINK_DO_LONGO` (`nucleo/comum.py`). "Publicar o episódio" oferece pôr os Shorts prontos junto (depois
  do episódio, um por dia). No Confirmar, `rascunhos.ligar_links_dos_shorts` liga cada Short ao longo que vai junto
  (`link_do_longo` = id do longo) ou troca a marca pelo link do canal. `pacote.texto_pedido` põe o longo primeiro e
  manda o Claude trocar a marca pelo link dele; `fila.trocar_links_dos_shorts` (no `conferir`) troca no texto da fila
  quando o link chega (o texto do TikTok/Reels sai dali; `legenda.base` nunca deixa a marca passar).
- **Vídeo relacionado do Short** (1.21.0, `publicacao/relacionado.py`): não existe na API do YouTube e só aceita vídeo no ar.
  `Contexto` lê a fila e os projetos uma vez; `alvo(short)` diz para qual longo ele leva e o estado: `no_ar`, `vai_sair` ou
  `sem_longo` (usa `rascunhos.link_dos_shorts`; projeto excluído = o link da descrição). `pacote.texto_pedido` só pede o campo
  para os `no_ar`, e o `resultado.json` ganha `"relacionado": "feito"|"falta"` (lido no `fila.conferir`). Os outros são
  `pendencias()`: fila + `publicacao.json` dos projetos. O pedido curto (`mandar`) leva só os marcados e grava
  `publicar\pacotes\pedido_relacionado_*.txt`; o Claude responde em `relacionado_*.json` (`ler_resultados`). O que já foi feito
  fica em `configuracoes\videos_relacionados.json`, pelo código do Short no YouTube. Tela: `paginas.relacionados_da_tela` e
  `Janelas.relacionados`; lida no máximo uma vez por minuto, porque passa por todos os projetos.
- **Live separada em episódios** (Fase 4): `rascunhos.rascunhos_de_longos(info)` → `(itens, avisos)`: um item por
  episódio `GERADO` sem entrada em `publicados()` nem item ativo na fila (os `gerar_de_novo` viram aviso), um por dia
  depois do último longo desta live na fila, série com `series.sugestao({"serie": {"nome"}})` (o próximo número) +
  `len(itens)`. `item["episodio"] = {id, numero, total}` (o `rascunho_longo` de um só também põe, total 1);
  `fila.rotulo_episodio`/`titulo_na_lista` = "Ep 2 de 4". `publicados(projeto, lista)` lê `episodios_publicados`
  (ou o `episodio_publicado` antigo como o do 1º episódio); `marcar_no_projeto` grava os dois (o antigo só com
  total 1; `link_video_completo` só do ep 1). Short: `episodio_do_short` (bisseção pelo `inicio` do corte n no
  cortes.json), `link_dos_shorts(pasta, n)`, `item["episodio_do_longo"]`; `longo_junto` casa pelo id do episódio;
  `rascunhos_de_shorts(..., depois_de={id: horario})`. `janela_principal._publicar_episodios` é o caminho do
  "Publicar" quando `episodios_da_live` tem mais de um. `projetos._passo_de_varios_episodios` acerta o passo.

## Vídeo longo
- **Aba Vídeos longos = 4 passos** (Juntar, Transcrever, Editar, Publicar). Juntar = janela
  `web/janelas.js` (`juntar`) + processo `python -m videos_longos.juntar <final.mp4> <partes...> [--transcrever]`. A "Edição do Claude" ficou só no botão
  direito: o título/descrição/tags o Publicar pede ao Claude se faltarem. O `edicao.json`
  existir NÃO quer dizer que o Claude editou (o Auto-Edit também cria): usar `pedido_edicao.tem_edicao_do_claude`.
- `videos_longos/pedido_edicao.py` (pedido, formato e normalização do `edicao.json`, plano de trechos),
  `editar_episodio.py` (cada trecho recodificado com corte exato, 2 trechos ao mesmo tempo, depois junta sem
  recodificar; outro no fim com `outro.py`), revisão `web/episodio.js`.
- **Cortes de pausa automáticos** (`videos_longos/pausas.py`, desde a 1.8.0): além dos trechos grandes do Claude,
  `montar_plano` tira as pausas sem fala (> 4 s), deixando 3 s antes de voltar a falar, 1 s depois, os picos de
  som do jogo (`atividade.json`, medido no "Gerar") e o que o Claude marcou em `manter` no `edicao.json`.
  `plano["secas"]` = emendas de pausa (corte seco, sem fade de vídeo). `"cortar_pausas": false` no `edicao.json`
  desliga só naquele vídeo.
- **Gasto do Claude na análise** (1.26.0): `classificar_fala.classificar(com_momentos=True)` pede os papéis E os melhores momentos
  na mesma leitura (`melhores_momentos.guardar`); a transcrição vai por `claude_local.compactar`; as respostas ficam em
  `analise\fala_respostas.json`, `melhores_respostas.json` e `cenas_respostas.json` (`shorts/conversa.Conversa`) até a etapa
  terminar. `ErroParar` (`ErroLogin`, `ErroLimite`) para a análise. `claude_local.ENXUTO` = opções que tiram o peso fixo de cada
  pedido. Modelo e esforço: `modelo:esforço`. Mosaicos: `classificar_cenas.grupos` (repetidas uma vez, teto `MAX_MINIATURAS`).
- **Papel de cada trecho** (1.23.0, `autoedit/papeis.py`, só contas): `classificar_fala.py` (cache `analise\fala.json`, versão 2)
  pede ao Claude `blocos` (`papel` preparacao/progresso/desfecho/contexto/conversa/tempo_morto, `depende_de`, `interesse`),
  `silencios`, `tentativas`, `efeitos` (com `prova`), `objetivo`, `depende_do_anterior`. Regra dura: desfecho que fica leva a
  preparação (`o_que_devolver`, `aparar`); conversa do corte do Claude vira sugestão (`conversa_vira_sugestao`: corte com
  `ativo: false`); no Auto-Edit, papo sem interesse = trecho `manter`/`papo_fora`/`revisado: false`. `conferir_edicao(pasta, dados)`
  aplica tudo numa edição que chega (`edicao_com_claude.salvar_edicao`: tela, ponte e "Colar edicao.json") e devolve as frases do
  que mudou. `conversas_que_saem` = a lista com os minutos.
- **Tela da trilha** (1.28.0): `interface_web/mesa.py` + `web/mesa.js`/`mesa.css`. Uma tela só para a live e a série: `mesa_abrir` e
  `mesa_mudar` devolvem a mesma resposta (`pecas`, `fora`, `entra` = o lugar em que a peça de fora entraria, `fiz`, `avisos`). As mudanças
  vão para `revisao_episodio.mudar` (live; `inteiro` = pontas exatas, `ajustar` = mexer nas pontas) ou `revisao_serie.mudar` (série).
  `revisarEpisodio` e `revisarSerie` abrem ela; as listas de antes são `revisarEpisodioLista` e `revisarSerieLista`.
- **Melhores momentos editado** (1.27.0): em `melhores` e `resumao` o `costurar` liga `plano["cheia"]`: cartões (no mínimo 45 s entre
  eles), efeito em cada reação de `eventos.json` (`_do_som`, 20 s entre eles, o Claude tem preferência), um sinal basta em vez de dois,
  música na abertura e depois de cada cartão. Sem recapitulação. Os efeitos que o dono desligou ficam em `plano["efeitos_desligados"]`
  (a tela lê dali). `episodio_melhores_editado: false` desliga. Medido no vídeo de verdade em `testes/test_melhores_editado.py`.
- **Costura do episódio** (1.23.0, `videos_longos/costura.py`, só contas): `costurar(plano, material)` devolve o plano com `emendas`
  (`l`, `j`, `escuro`, `recap`), `cartoes`, `recap`, `efeitos`, `contadores`, `musica`, `inseridos {k: quadros}` (capítulos e
  `episodios.tempo_final` contam com eles) e `avisos`. Desligada (`episodio_costura`), o plano volta como veio. As escolhas do dono
  ficam em `edicao.json["costura"]` (`cartoes`, `efeitos_fora`, `anterior`, `recapitulacao` por id do episódio) e valem para a
  emenda a até 3 s do tempo que ele viu (uma escolha, uma emenda). Quem desenha é o `pecas_episodio.py`: pedaço = tupla de 8 campos, o
  último é um dicionário (`som`, `fx`, `cartao`, `recap`...); `proteger_palavras` encolhe cada fade para caber no silêncio que existe
  ali. `retomar.guardar_prontos` guarda os pedaços por `assinatura` (o arquivo do outro e a qualidade entram nela), por
  `episodio_guardar_pedacos_dias`. Com outro, o último pedaço é dele, em velocidade normal (`costura.fim_normal`) e sem efeito nem
  contador: `material(..., outro=transição)` já tira do plano o que cairia ali, para a tela não prometer o que não sai.
- **Introdução do episódio** (1.23.0): marcada em segundos cheios pelo Claude, vai para a pausa mais perto (`papeis.na_pausa`,
  `pedido_edicao.protegidos_da_edicao(dados, palavras)`). `papeis.introducao_fica` devolve a introdução se os cortes do Claude levam mais
  da metade; se ela saiu mesmo assim, `costura.introducao_ficou` = False vira aviso na revisão, com o botão de devolver.
- **Recapitulação** (1.23.0, `videos_longos/recapitulacao.py`): processo próprio; o Claude escolhe 3 ou 4 falas do que ficou no
  episódio anterior (`o_que_ficou`: sem contar as pausas que o Studio tirou), a frase é conferida na transcrição e vira clipe com
  respiro (`clipe`). Guardada em `analise\recapitulacao.json`, por episódio, com uma chave: o anterior, o vídeo dele, um resumo do que
  ficou nele (`_o_que_corta`: título e cartão não contam) e o motivo. Antes de perguntar ao Claude, `obter` confere o lugar dela no
  episódio (`costura.lugar_da_recapitulacao`) e o vídeo do anterior (`problema_do_video`: sumiu, não abre, sem som, outra duração).
  Nada dela impede o episódio de sair: vira aviso.
- **Pontas de corte**: o plano leva cada ponta até 2 s para uma pausa (`ponto_silencio`), menos as marcadas em `remover[].justo`
  (`["inicio", "fim"]`): são as que uma decisão do dono na revisão já pôs entre duas palavras. Cartão do dono guarda `tempo` e `de` (o
  corte inteiro): se a ponta andar, `costura.mesmo_corte` acha a emenda de novo.
- **Tela "Revisar o episódio"** (1.23.0): contas em `videos_longos/revisao_episodio.py` (`contexto`, `mostrar`, `mudar`: o MESMO plano
  da geração, e um teste de ponta a ponta confere), ações `episodio_revisar/mudar/desfazer/recapitular` em `interface_web/episodio.py`
  (também na ponte), tela em `web/episodio.{js,css}`. "Manter" só muda cortes que existem e "Tirar" cria um corte em `cortes`: pôr um
  trecho do editor num projeto que não tem nenhum desligaria o corte de pausas.
- **Dois sinais** (1.23.0, `videos_longos/dois_sinais.py`): nos melhores momentos e na retrospectiva, câmera em destaque, zoom, flash e
  câmera lenta só ficam no roteiro se o detector (ou o volume que pula 3 dB) confirma a reação, ou se o momento está `marcado`. O que o dono liga na
  revisão não passa por aqui. No episódio, quem confere é `efeitos_video.aprovar`.
- **Separador de episódios** (`videos_longos/episodios.py`, Fase 1 de 4 da próxima versão; ainda sem tela): campo
  `episodios` no `edicao.json` = `[{id, inicio, fim, titulo, descricao, tags, capitulos [{tempo, titulo}], motivo,
  origem claude|sinais|manual, aprovado}]`, tempos da LIVE ORIGINAL. `normalizar()` conserta (ordem, 1º em 0, sem
  buraco/sobreposição, último no fim da live, divisas < 1 s viram uma); sem o campo (ou 1 só) = um episódio, tudo como
  antes. A live é editada UMA vez: `montar_plano(..., intervalo=(a, b))` monta o plano inteiro e chama `restringir()`
  (apara os trechos na divisa, no mesmo quadro: nada some nem repete; remapeia `secas` e `velocidades`). Funções:
  `dividir`/`juntar`/`mover_divisa` (capítulos vão junto, `aprovado` volta a False), `grudar` (divisa vai para dentro
  de um corte a até 30 s, senão para a pausa entre palavras; bisseção), `tempo_final`/`duracoes_finais` (bisseção nos
  trechos do plano), `dados_do_episodio` (textos e capítulos do episódio; o que faltar vem da live, título +
  "(parte N)"). `editar_episodio --episodio K[,M]`: `do_episodio(ctx, k)` → `episodio\epK\` (mp4 + `episodio.json`
  com `episodio`, `total_episodios`, `id`, `inicio`, `fim`, `trechos` + `textos_episodio.txt`), outro em todo
  episódio, o vídeo anterior da pasta vai para `antigos\`; sem `--episodio` numa live dividida = todos, um de cada vez.
  Temporários em `_temp\epK\` (só esse sai no fim). `_aproveitar_pedacos`: com plano diferente, os pedaços prontos
  iguais (mesma parte, vídeo, codificador e som; nunca o último com outro) são renomeados e não refeitos.
  `retomar.argumentos(pasta)` = `["--episodio", "K"]` para o "Continuar" do Início. Gerar uma live dividida manda o
  episódio único antigo (`episodio\*.mp4` + `episodio.json`) para `antigos\` (`guardar_episodio_unico`); episódio
  sem trecho nenhum = erro claro. `PREFIXO` ("[k/n] Episódio k") vai na frente do andamento (a tela Tarefa usa o
  primeiro `[k/n]`; os pedaços vão entre parênteses). `episodios` está em `CAMPOS_AUTOEDIT` (a Edição do Claude
  de novo não apaga a divisão).
- **Onde dividir** (`videos_longos/dividir_com_claude.py`, Fase 2): `plano_da_live(pasta)` = plano com os cortes de
  agora (usa o `atividade.json` se já medido; nunca mede). `transcricao_do_que_fica` = falas do que fica + marcas
  `[=== HH:MM:SS do vídeo editado ===]` a cada 15 min + `[... saiu X ...]` nos cortes ≥ 60 s (as marcas começam com
  `[` e não têm hífen por causa do `claude_local.dividir_transcricao` / `intervalo_da_parte`). `momentos_que_ficam`
  (melhores.json, até 300). `sugerir_com_claude(pasta, nome, cfg, cancelar, progresso, avisar)` (mesma assinatura do
  `editar_longo`, para a `JanelaClaude`): partes via `pedir_partes` (`"continua": true` = o 1º item da parte segue o
  episódio anterior; `juntar_partes`), live em partes = pedido final só dos textos (`pedido_textos`,
  `validador_textos`). `finalizar` gruda cada divisa (`episodios.grudar`), capítulos em segundos, `origem` claude,
  nada aprovado. `sugestoes_pelos_sinais` = cortes ≥ 60 s e silêncios ≥ 45 s no que fica, os mais fortes primeiro,
  nunca a menos de `duracao_minima` (editado) de outra/das pontas, troca de cena (`analise\imagem.json`) a até 10 s
  vira o ponto; devolve sugestões, não divide. `salvar_divisao` grava `episodios` (cópia em `edicao.antes_de_dividir.json`).
  Avisos: `episodios.duracao_minima/curtos/avisos` (`episodios_duracao_min_min`, padrão 10). Comando sozinho:
  `python -m videos_longos.dividir_com_claude <pasta> [--sinais]`.
- **Episódios na tela** (Fase 3): `editor/estado.py` guarda `episodios` (lista normalizada; `[]` = um só,
  `lista_episodios()` devolve sempre pelo menos um) na foto do desfazer; `dividir_episodio`, `juntar_episodio`,
  `mover_divisa` (sem histórico; o passo entra no `fim_do_arrasto`), `grudar_divisa` (borda de corte resolvido,
  senão o ímã de palavra/troca), `aprovar_episodio`, `renomear_episodio`, `trocar_episodios` (a divisão do Claude),
  `duracoes_episodios` (pelo `mapa()` do editor: a mesma conta do "Editado"), `divisas_sugeridas` (sinais, só dica,
  fora do desfazer). `para_dict()` grava `episodios` no longo. Na tela: faixa de episódios do
  `web/timeline.js` e aba Episódios do `web/editor.js`; as ações ficam em `interface_web/cortes.py` (`episodios_*`) e gerar =
  `videos_longos.editar_episodio pasta --episodio 1,3`. `episodios.situacao_gerados(pasta, lista)` = gerado / gerar_de_novo
  (o `episodio.json` de `epK` tem outro `id`/`inicio`/`fim`) / falta. `nucleo/etapas.py`: `_resumo_edicao` traz
  `episodios` (com `final` de cada um) quando há mais de um; `numeros_longo` junta `gerado` e `agendado`
  (`projeto.json` `episodios_publicados`, Fase 4); `etapas_longo` usa `ETAPAS_LONGO_VARIOS`; `contagem_episodios`.
  `projetos.estado_episodio` também olha `episodio\ep*\*.mp4`.
- **Retrospectiva / compilação** (Fase 5 = motor, Fase 6 = telas): projeto `shorts\<nome>\` com `projeto.json`
  `{"tipo": "compilacao", "nome", "fontes": [nomes de projeto, na ordem], "alvo" (s), "origem", "serie_das_fontes"}`
  (`compilacao.criar`, nunca escreve por cima: nome usado ganha " (2)"). `videos_longos/compilacao.py`: `info_fonte`
  (ep = `serie.episodio` ou `numero_do_nome` "#12"/"ep 12"/"parte 3"; data = `data` do projeto, do nome, da
  publicação ou do arquivo), `da_serie` / `do_periodo` / `todas_as_lives` (compilações ficam de fora),
  `fontes_do_projeto` (sem número = posição), `faltam_melhores`. `momentos(fontes)` = os `analise\melhores.json` com
  a folga (2 s / 1,5 s) e id `M1..` (o Claude responde por id). `escolher_pelas_notas` = cota (o melhor que cabe de
  cada live) + notas até o alvo, teto 35% por live (com 3+), clipe ≤ 40% do alvo, sem sobrepor na mesma live (só
  compara com os da mesma fonte). Claude: `pedido` + `lista_resumida` (corta as notas baixas acima de 150 mil
  letras) + `validador` (ids, repetidos, soma entre 60% e 140% do alvo, capítulos com id escolhido) + `da_resposta`
  (ordem cronológica; o 1º clipe sempre começa capítulo). `escolher(pasta, usar_claude, cancelar, avisar, pedir)`
  grava `compilacao.json` `{versao, alvo, origem claude|notas, titulo, descricao, tags, clipes, sobras}`; clipe =
  `{projeto, video, inicio, fim, nota, titulo, ep, capitulo}` (`capitulo` = texto: começa um capítulo nele, vai junto
  se o clipe mudar de lugar). Para a tela: `tirar` (capítulo passa para o próximo), `mover`, `ajustar` (±s, mínimo
  2 s), `trocar_por_sobra` (sempre devolvem cópia). `python -m videos_longos.compilacao <pasta> [--sem-claude]`.
  `videos_longos/preparar_fontes.py` (processo): `<lista.json>` `[{video, serie, ep, data}]` (vídeos baixados →
  projeto leve com `projeto.json` `fonte_baixada: true`, `serie`, `data`; mesmo nome de outro vídeo = erro) ou
  `--projetos <pastas>`; faz só `transcrever_audio`/`gravar_arquivos` (se falta) + `melhores_momentos.classificar`;
  erro numa live não para as outras. `sugerir_lista(videos, serie)` / `videos_da_pasta` para a tela.
  `videos_longos/gerar_compilacao.py` (processo): `formato` (maior altura ≤ 1080 em 16:9; FPS com mais tempo de
  clipe, ≤ 60), `Silencios` (por live, calculado uma vez: cortes do Padrão `analisar.sugerir` se analisada, senão
  `pausas.pausas_para_cortar`; bisseção por clipe), `plano` (pedaços; transição `compilacao_transicao` só na troca de
  clipe), cada pedaço com scale+pad+fps (`comando`, áudio PCM; sem áudio = `anullsrc`), outro como mais um pedaço
  (clareando), `editar_episodio.juntar` + `metadados_capitulos`. Pedaço pronto = `.ok` com nome pelo hash do que ele
  tem (`nome_do_pedaco`): gerar de novo pula os prontos. Saída `episodio\<título>.mp4` + `episodio.json`
  (`compilacao: true`, `assinatura` dos clipes) + `textos_episodio.txt`; o anterior vai para `antigos\`.
  Desde a 1.21.0 isto só serve as retrospectivas antigas (a nova: "Retrospectiva do ano", no fim). `--preparar` chama
  `preparar_fontes.preparar_da_compilacao`. **Tela**: `interface_web/extras.py` + `web/janelas.js` (`retrospectiva`): só abre, muda e
  gera as que já existem; cada mudança = `compilacao.gravar` na hora. `ja_rodando(pasta)`
  impede montar/gerar duas vezes. `compilacao.assinatura` (md5 de projeto/início/fim) diz se o vídeo gerado é o da
  lista de agora. Lista de projetos: `info["tipo"]`/`info["fonte_baixada"]`; `projetos._passo_da_retrospectiva`
  (`proximo_longo` retro_montar → retro_revisar → publicar → pronto; `etapas.etapas_compilacao`:
  montada/gerada/agendado; `numeros_compilacao`) e `_passo_da_fonte_baixada` (`proximo_longo` "fonte"). `interface_web/dados.py` esconde retrospectiva e
  baixada da tela Shorts; o Início também não as
  põe nos cartões de transcrever/Shorts. Publicar: `rascunho_longo` pega título/descrição/tags do `compilacao.json`
  quando `episodio.json` tem `compilacao`; `publicar_longo` não pede os textos do episódio.

## Auto-Edit e editor de vídeo (desde a 1.9.0)
- **Olhos** (`autoedit/olhar_tela.py`): duas imagens por momento em `analise\mosaicos\olhar\` (6 quadros; o auge do original e como
  fica no celular), até 6 momentos por pedido, guardado em `analise\olhares.json` (vale enquanto os tempos mudarem até 0,5 s).
  `foco` e `area` vão de 0 a 1 na tela inteira. O id dos Shorts é `short_<ini>_<fim>`, o que `plano_visual` procura. Para
  `efeitos_video`, converter com `para_efeitos`. Quem chama: `shorts/escolha.py` e, para corte que não passou por ela,
  `gerar_shorts.olhar_os_que_faltam`. Posição em porcentagem: a grade foi testada e errava mais.
- **Vozes** (`autoedit/vozes.py`): só em volta das reações mais fortes (`material.janelas_das_vozes`, até `vozes_maximo_min`);
  `analise\vozes.json`, com a força calculada na leitura. As marcas entram por `shorts/material.py`: não copiar para `eventos.json`.
- `app/autoedit/`: "Analisar a live" (`analisar.py`, processo escondido `python -m autoedit.analisar <pasta>`, progresso
  `[k/n] nome xx%`). Etapas com cache em `<projeto>\analise\` (assinatura = tamanho + data do vídeo): `proxy.py`
  (proxy.mp4 540p + miniaturas PNG), `sinais_audio.py` (som.json: volume 0,1 s em escala de dB, onda base64, VAD do
  faster-whisper), `sinais_video.py` (imagem.json: movimento/brilho/trocas só na área do jogo; `base.mascara_jogo`),
  `classificar_cenas.py` (mosaicos 4x4 → `claude -p` com `--tools Read --add-dir`), `classificar_fala.py` (papo fora +
  introdução). `decidir_cortes.py` = conta fixa (determinística) com as regras de `predefinicoes.py`
  (`padrao/predefinicoes_corte.json` + a do PC). `analisar.sugerir()` refaz só a conta (instantâneo).
  Desde a 1.10.0: `analisar_com_andamento()` grava `analise\analisando.json` (última linha de progresso,
  a cada 3 s; `andamento(pasta)` = rodando se atualizado há < 30 s). `nucleo.transcrever --analisar` (aba Vídeos
  longos) analisa logo depois de transcrever. O editor, numa live sem análise, começa sozinho
  (`_analise_automatica`) ou acompanha a que já roda (`_acompanhar_analise`); fechar o editor não cancela.
  "Analisada" = tem trechos ou `som.json` + `imagem.json` (a `predefinicao` sozinha NÃO conta: o editor grava ela
  ao salvar). `autoedit_ativo()` = só com `trechos`.
  Desde a 1.11.0: etapa 7 `melhores_momentos.py` (Claude dá nota 1-10 a cada momento → `analise\melhores.json`;
  `escolher()` pega pelas notas até o alvo; o resto vira corte `fora_melhores`). `versoes.py` monta as versões
  (padrao, enxuto, bem_enxuto = `predefinicoes.mais_rigida(regras, rodada)`, melhores, resumao) e a duração de cada
  uma; o editor troca com `estado.trocar_versao()` (fica só o `manual`) e grava `versao_edicao`. Editor: linha do
  tempo "como ficou" (`Timeline.definir_como_ficou`, `MapaTempo.original()` = final → original) e "Cortar mais"
  (`estado.cortar_mais`, rodadas cada vez mais rígidas só no que ficou).
  Mais rápida (1.19.3): as etapas 2-4 (som, imagem, miniaturas) rodam juntas, e as 5-7 (Claude: cenas, conversa,
  melhores) também (`analisar.juntas`; erro numa avisa as outras pelo `evento`). A tela vê uma linha só por grupo
  (`base.em_grupo`; `progresso` guarda a fração de cada etapa em `_feito` e soma pelos pesos). A imagem lê só os
  quadros-chave da versão leve (`sinais_video.medir(..., so_quadros_chave=True)`, `-skip_frame nokey`: o proxy tem um
  a cada 0,5 s = os 2 por segundo medidos; se vierem quadros de menos, lê todos). No "Transcrever + analisar",
  `transcrever.adiantar_versao_leve` começa o proxy numa linha de fundo junto com o Whisper
  (`proxy.VersaoLeveAdiantada`, calada com `base.calado`; `autoedit_versao_leve_junto` = auto/sempre/nunca) e a
  etapa 1 da análise espera ela (`tempos["espera_versao_leve"]`); se falhar, a etapa 1 faz de novo.
  Desempenho (1.11.1): `trechos.resolver` / `_sem_sobrepor` = varredura em ordem; `MapaTempo` usa bissecao;
  `decidir_cortes._sem_cortar_palavra` / `_tem_palavra` = bissecao nas palavras. Nada de laço "cada X contra todos"
  nessas contas (live de 9 h = ~80 mil palavras e milhares de sugestões). `testes/test_desempenho.py` compara com o
  jeito antigo e mede o tempo. `versoes.todas()` recebe os sinais/palavras que o editor já leu.
- **Detector de sons** (1.21.0, `autoedit/eventos.py`): o modelo CED-tiny (sherpa-onnx, 28 MB, sha256 conferido) ouve janelas
  de 2 s a cada 1 s, com o som vindo do ffmpeg em pedaços. Em `analise\`: `eventos_leitura.json` (notas e volume, a parte
  demorada) e `eventos.json` (a conta). Mudar limiar ou transcrever de novo refaz só a conta; mudar `sons_janela`/`sons_passo`
  escuta de novo. Evento = `{tipo, inicio, fim, forca, classe, sinais}`, em ordem, até 60 s cada (`MAIOR`; é o que deixa
  `na_janela` ser busca binária). Grito = voz acima da média móvel dela (`sons_media_min`), só onde há palavra, o modelo ouve
  voz e ela se destaca do fundo; o modelo concordando aumenta a força. `silencio_explosao` = som baixo e um salto que passa do
  normal e da fala mais forte dele; com reação em até 2 s, vira também `susto`. `choro` e `comemoracao` ficam desligados
  (limiar 0: não deu para medir). Para usar: `detectar` (None = desligado ou falhou; nunca derruba quem chamou), `guardados`,
  `na_janela`, `perto`, `densidade`, `transcricao_com_marcas` ([RISADA 3s], [GRITO], [SUSTO], [SILÊNCIO 2s]),
  `faixa_do_microfone`. Na análise roda com as etapas 2-4 (`analisar._escutar_sons`): a barra da etapa 2 é a dele e o som vira a
  n+1. **Falta de marca não quer dizer falta de reação**: usar como reforço. Medir: `testes/medir_eventos.py` (`misturas`,
  `real` com as marcas do dono, `tempo`).
- `edicao.json` versão 3: o do Claude (`remover`, `manter`, `capitulos`...) + `trechos` (acao manter/cortar/acelerar,
  origem auto/manual, revisado), `marcadores`, `introducao`, `serie`, `predefinicao`. `trechos.resolver()`: manual ou
  revisado vence a sugestão; introdução e `manter` do Claude protegidos (só corte manual com `forcar`). Com
  `trechos` (só a `predefinicao` não basta, desde a 1.10.0), `montar_plano` usa os trechos e DESLIGA o corte de pausas da 1.8.0 (`pausas.py`).
  `plano["velocidades"]` = trechos acelerados (setpts + atempo em `render_parte`). O episódio continua de onde parou
  (`_temp\episodio\plano.json` + `feitas.json`); o pedaço guardado só vale se `pedaco_inteiro` (abre, tem a duração certa e o
  `.wav` tem os bytes que o começo dele diz), e o vídeo pronto passa por `duracao_errada`. Desde a 1.10.0, `partes_do_plano` divide trechos
  longos em pedaços (`dividir_em_pedacos`, `episodio_pedaco_max_s` = 300 s) que emendam sem fade (`continua_ini` /
  `continua_fim`; partes = tuplas de 7 campos, `_parte()` completa as antigas). Ao abrir, o Studio pergunta se quer
  continuar um episódio pela metade (`videos_longos/retomar.py`); ao fechar com tarefa rodando, pergunta e para tudo
  (`tela_tarefa.rodando()`, `parar()` usa `taskkill /T` no Windows).
- **Editor na tela**: `web/editor.js` + `web/timeline.js`. Longo: `interface_web/cortes.py` (`editor_mudar`: cada botão é uma conta
  do `editor/estado.py`, testável sem tela) e `/api/salvar`. O mesmo desenho serve o "Ajustar o corte" do Short (`web/ajustar.js`,
  `corte_abrir`/`corte_mudar`/`corte_salvar`). O vídeo é o do próprio navegador, tocando a cópia leve (sem ela, o original).
  `editor/arquivos.py` lê e grava. Short: `edicao_shorts\NN_autoedit.json` (limites + trechos); `gerar_shorts.medir_corte(..., pasta)`
  lê os `internos`, `montagem` corta com trim+concat e a legenda passa pelo `MapaTempo`.
- **Som do Short**: `interface_web/som_do_short.py` + `web/som.js` (quem fala, música, efeitos; trechos para ouvir em
  `DADOS_APP\temp\ouvir`).

## Espaço em disco (limite e "Liberar espaço")
- `nucleo/espaco.py` (sem tela, testado em `testes/test_espaco.py`): categorias de cada projeto (`copia_leve` =
  `analise\proxy.mp4` + `miniaturas\` + `mosaicos\` = `limpeza.copia_leve`; `episodio`/`shorts` =
  `limpeza.gerados` de `episodio\`/`prontos\`; `original` = `limpeza.video_original`; `resto`). Tamanhos com
  `limpeza.tamanho_dos_itens` (hard link conta uma vez), guardados num cache pela data das subpastas (`SUBPASTAS`,
  só `stat`) por no máximo 10 min. `ultimo_uso` = data de `projeto.json`, `cortes.json`, `edicao.json`, `prontos`,
  `episodio`. `situacao()` usa a fila (`ATIVOS` = pendente) e, com a aba Reels e TikTok ligada, o
  `redes_sociais.json` (Short esperando as redes dentro da janela de dias não conta como publicado).
  `retrato(pastas, rodando=...)` junta tudo (roda em segundo plano); `sugerir()` = uma passada do mais antigo para o
  mais novo (cópia leve, episódio publicado, Shorts publicados) + uma passada só das lives de projeto todo publicado;
  pula projeto com pendente na fila ou tarefa rodando; para quando basta.
- Ajustes: `limite_espaco_gb` (150) e `espaco_livre_minimo_gb` (50), 0 = desligado (`espaco.limites`).
- **Aviso ao abrir**: `interface_web/abertura.py`. **Tela** Liberar espaço: `web/janelas.js` (`espaco`) + `interface_web/paginas.py`; mandar
  para a Lixeira roda em segundo plano (`limpeza.mandar_para_lixeira` / `excluir_projeto`, + `pacotes_dos_videos`).
- A cópia leve some → o editor refaz sozinho: `autoedit/proxy.falta_copia_leve` (analisada, sem proxy ou miniaturas)
  → a ação `copia_leve` roda `python -m autoedit.proxy <pasta>` (só proxy + miniaturas). O Excluir
  "Só o episódio" também leva a cópia leve (`limpeza.itens_para_excluir`).

## Reels e TikTok (1.12.0)
- Tela em `interface_web/paginas.py` + `web/telas.js` (`TelaRedes`; "Contas do robô" em `janelas.js`) e pasta `app/redes_sociais/`. Ganchos no resto do
  código marcados `# redes sociais (1.12.0)`.
  `"redes_sociais_ativo": false` = a aba some. Remover de vez: `docs/REDES SOCIAIS.md`, seção 9.
- Estado: `<pasta de trabalho>\configuracoes\redes_sociais.json` (mesmos `id` da fila do YouTube). Toda mudança por
  `estado.alterar(funcao)` (trava curta `.trava` com O_EXCL): a aba e o processo do robô escrevem ao mesmo tempo.
- `lista.py`: aparece o Short da fila (inclusive `oculto`) com dia <= hoje e status agendado/publicado (ou
  enviando/erro com aviso); libera quando `agora() >= horario`. `legenda.py`: título + descrição da fila (ou
  `legenda_editada`), 2200 em UTF-16, 30 hashtags no Instagram.
- Robô: `navegador.abrir()` (patchright importado só lá dentro; Chrome/Edge instalado, `headless=False`,
  `no_viewport=True`, perfil `DADOS_APP\redes_sociais\navegador\<chrome|msedge>`). Os passos (`tiktok.py`,
  `instagram.py`) só falam com o `Robo` (os testes usam um robô falso). Seletores TODOS em `seletores.py`.
- **Nunca postar duas vezes:** `publicar_clicado` é gravado ANTES do clique; erro antes = `erro` (tenta de novo até
  `redes_sociais_tentativas`); depois = `conferir` (nunca tenta sozinho); robô morto (batida > 3 min) vira erro/conferir
  pelo passo; `robo.trava` (PID) = um robô por vez. A legenda é lida de volta antes de publicar.
- Processos: `python -m redes_sociais.postar <ids> [--redes] [--ensaio]`, `--teste <rede>`; `redes_sociais.conectar
  <rede>|--abrir`. Nenhuma linha de saída pode terminar em ": " ou "? " (a tela Tarefa acha que é pergunta).
- **Nada pessoal no log:** só o NOME do cookie de sessão, só o passo no `studio.log`; prints/HTML de erro ficam em
  `DADOS_APP\redes_sociais\erros` (nunca no relato de bug nem no GitHub). Nenhum arquivo com "token" no nome.
- Os seletores da 1.12.0 não foram conferidos com as contas do canal antes do lançamento (o dono decidiu testar no
  uso): o primeiro bug de "não achei o botão" se resolve olhando o print/HTML em `erros\` e mudando `seletores.py`.

## Interface (telas em HTML, a única desde a 1.30.0)
- **Como abre:** `main.py` → `interface_web/janela.abrir_studio()` (mesmo processo). A primeira vez, a pasta de trabalho e a placa
  NVIDIA são perguntadas na própria tela (`programa.py` + `web/programa.js`). `acoes.JANELA["webview"]` guarda a janela (escolher
  arquivos, fechar ao atualizar). Fechar com tarefa rodando pergunta e para todas.
- **Só há um Studio (1.30.0):** o antigo (Tkinter, `app/interface/`, player mpv) foi apagado; `testes/test_studio_unico.py` barra a volta.
- **Arrastar vídeo do Explorer:** só a janela sabe o caminho do arquivo: `janela._aceitar_arquivos` → `window.app.soltou([...])` →
  `videos_soltos` (`do_claude.py`) → pergunta Shorts ou vídeo longo.
- **Pedidos ao Claude à mão:** `do_claude.py` (pedir/copiar/colar a edição do longo e os cortes, analisar várias lives em fila).
- **Botões das telas:** `POST /api/acao` → `acoes.executar` tenta, nesta ordem, `paginas` (Publicação, revisão de
  publicar, Reels e TikTok, Configurações, Liberar espaço), `legendas` (revisar Shorts), `extras` (juntar,
  retrospectiva), `abertura` (ao abrir: novidades, versão nova, espaço, pacotes antigos) e as ações próprias
  (transcrever, cortes, gerar, episódio, excluir...). `Aviso` vira `{ok: false, aviso}` (texto para a pessoa).
- **Tarefas:** `acoes.rodar_script` (Popen dos mesmos módulos de sempre, progresso por `nucleo.progresso.Andamento`)
  e `acoes.rodar_funcao` (linha separada). `GET /api/tarefas` (a tela lê a cada 1,5 s: `comum.js` `Tarefas`), que
  também grava o `rodando_agora.json`. Pergunta de um script (ex.: "substituir?") vai para a tela e volta por `responder`.
- **Listas:** `GET /api/lista?tipo=shorts|longos` (`dados.py`, etapas e botão principal de cada projeto).
- **Arquivos para a tela:** `/midia/arq?c=` (com Range) e `/midia/mini?c=&l=&a=&s=` só entregam arquivos de dentro
  da pasta de trabalho / publicar ou o vídeo original de um projeto (`acoes._arquivo_permitido`). `/midia/capa` sem
  capa faz um quadro do vídeo original.
- **Tela:** `web/index.html` + `estilo.css` (cores do design) + `telas.css` (telas e janelas novas); `comum.js`
  (`api`, `Dialogo`, `Avisos`, `Tarefas`, ícones), `telas.js` (`TelaProjetos` para Shorts e Vídeos longos,
  `TelaTarefas`, `TelaPublicacao`, `TelaRedes`, `TelaConfig`), `janelas.js` (`Janelas`: uma janela por cima de cada
  vez, Esc fecha), `app.js` (Início, menu, busca, abertura). Testes: `testes/test_1_19_0.py`.

### Histórico (1.17.0 e 1.18.0)
- Plano e etapas: `docs/INTERFACE_NOVA.md` (Tkinter -> telas em HTML no pywebview, uma parte por versão).
- **Quem o motor atende (1.21.0):** `Pedido._de_fora` recusa (403) endereço (`Host`) que não seja o do próprio motor e, em `/api/`
  e `/midia/`, pedido que o navegador diz vir de outro site (`Origin`, `Sec-Fetch-Site`). Nome de projeto passa sempre por
  `comum.nome_de_pasta`. Testes: `testes/test_portas.py`.
- `app/interface_web/`: `janela.py` (processo separado, `rodar_script("interface_web.janela", nome, console=False)`
  pywebview + Edge WebView2; ao fechar com mudança pergunta via
  `window.temMudancas()`), `servidor.py` (motor em `127.0.0.1`, porta livre; só projetos de `PASTA_SHORTS`:
  `/api/projetos`, `/api/editor` (lê com `ler_edicao_longo`), `/api/versoes` (`versoes.todas`), `POST /api/salvar` (`GravadorLongo`: `edicao.anterior.json` na 1a gravação; marcador de
  capítulo vira capítulo; grava `versao_edicao`), `/midia/video` com Range (o player pula), `/midia/folha`),
  `web/` (`app.js` Início + `?p=` abre direto no editor, `editor.js` player/lista/salvar, `timeline.js` canvas (e a barra de rolagem embaixo dele) com
  "andares" da onda e busca binária no resultado). Cores das telas novas: variáveis no começo do `web/estilo.css`. Testes: `testes/test_1_17_0.py` (servidor de verdade numa porta livre).
- **Início (1.18.0, layout "Grafite + Foco")**. Dados em `/api/inicio`, montados por `interface_web/inicio.py`:
  `proximos_passos` ordena por `ORDEM` (Shorts revisar → longo revisar → longo publicar → gerar → cortes →
  transcrever, depois vídeos soltos; o mais recente primeiro), etapas de `info["etapas"]`/`["etapas_longo"]` com a
  "da vez" marcada; lote parado (`shorts.lote`); semana (`publicacao/semana.dias_da_semana`); disco. O "Rodando
  agora" vem de `nucleo/rodando_agora.py`: o Studio grava `DADOS_APP\rodando_agora.json` no `auto_atualizar` (4 s,
  só enquanto roda algo) e quem lê ignora arquivo com mais de 15 s. Na tela (`web/app.js`): lê de novo a cada 4 s;
  botão do passo abre o editor novo quando `editor` = true, senão avisa que é no Studio; `Busca` = Ctrl+K.

## Automação pelo Claude (1.19.1: a ponte por arquivos)
- `interface_web/automacao.py`, ligada por `janela.abrir_studio` (só no Studio, não no editor aberto pelo Studio de
  antes) numa linha separada; desliga quando a janela fecha (grava `studio_aberto: false`).
- Pasta `PASTA_CANAL\automacao`: `pedidos\*.json` (`{"acao", "dados"}`; olhada a cada 1 s; JSON quebrado espera 10 s
  antes de recusar), `respostas\<mesmo nome>.json` (guarda as 200 últimas), `estado.json` (a cada 3 s: tarefas,
  projetos com etapas e `acao_do_proximo_passo`, `videos_soltos`), `para_o_claude\` (pedidos de cortes/edição) e
  `LEIA-ME PARA O CLAUDE.md` (cópia de `docs/AUTOMACAO.md`, ou do `AUTOMACAO.md` na raiz do app instalado).
- `automacao.executar`: ações próprias (`juntar` por pasta, `pedido_cortes`/`salvar_cortes` e
  `pedido_edicao`/`salvar_edicao` com o mesmo validador do `claude -p`, `escolher_versao` = trocar a versão no editor e
  salvar (`servidor.salvar`), `publicar`/`publicar_confirmar` com `so_arquivo`); as outras vão para `acoes.executar`.
  Só passa o que está em `PERMITIDAS`, que é a tabela "Todas as ações" do `docs/AUTOMACAO.md` (um teste confere que as duas
  dizem o mesmo): botão novo na tela **não** entra na ponte sozinho. Caminhos aceitos e devolvidos a partir da pasta de
  trabalho (`caminho_do_claude` / `relativo`): o Cowork vê a pasta com outro endereço.
- Tarefa encadeada: `acoes.rodar_script(..., depois=f)`; quando termina bem, `f()` começa a próxima e `Tarefa.seguinte`
  guarda o id (o "juntar e transcrever" usa isso).


## Edição automática (`app/automatico/`, 1.31.0)
Plano, regras e andamento em `docs/PLANO AUTOMATICO.md`. Chave `automatico_ligado` (vem desligada).
- **Linha do motor** (`motor.py`): roda dentro do Studio (`janela.abrir_studio` liga e desliga), uma por PC (`automatico\motor.lock`). A cada
  2 s, `tick()` recolhe o que terminou, olha a pasta (de minuto em minuto) e começa o que couber. Estado em
  `<pasta de trabalho>\automatico\fila.json` (itens, passos, o que já foi visto na pasta, pausa e espera do Claude).
- **Escolher vídeo** (`automatico_escolher` → `Motor.editar_escolhidos`): o dono escolhe gravações de qualquer pasta. Entram na frente da
  fila, juntando as partes como as da pasta; o que não entra volta com o motivo. Com `pedido_ligado`, esperam o dono conferir.
- **Passos** (`passos.py`): cada um tem "já foi feito?", que olha o **disco** do projeto, e "rodar", que chama o mesmo módulo do botão da
  tela. Por isso uma queda não repete nada. Duas pistas: `pesado` e `claude`; analisar e gerar o episódio ocupam as duas.
  Cadeias: base → análise → Shorts e episódio. A falha numa não segura a outra.
- **Embrulho** (`passo.py`): `python -m automatico.passo <trava> <pid do Studio> <módulo> <args>`. Prioridade baixa, trava por pista, para junto
  com o Studio (Job Object no Windows, grupo de processos no Linux) e fecha a entrada: uma pergunta como "Gerar assim mesmo?" não
  prende a fila.
- **O clique do dono vence**: `acoes.rodar_script` e `rodar_funcao` avisam `acoes.ANTES_DO_CLIQUE` (projeto, módulo, nome), e o motor para o
  passo dele no mesmo projeto sem contar como falha.
- **O que não conta como falha**: limite e login do Claude (nova tentativa a cada 30 min, um aviso só), disco cheio, HD desligado.
- **A edição do dono**: `automatico.json` no projeto guarda a marca do `edicao.json` que o automático deixou. Marca diferente = o dono mexeu, e
  nada é decidido ali. `edicao.antes_do_automatico.json` é a cópia para desfazer.
- **Vídeo juntado** fica em `videos\juntadas\` (o vigia só olha a raiz). O original nunca é copiado nem movido.
- **Tela** (`interface_web/prontos.py`, `web/prontos.js`): só mostra vídeo conferido (`publicacao.medir_video` com `so_medir`, sem o Claude).
  "Postar" chama `paginas.revisar_*` e abre a revisão. Descartar grava `automatico\sinais.json`.
- **Escolhas só deste PC:** no modo desenvolvedor, ligar o automático e a pasta das gravações vão para `config_deste_pc.json` (em `DADOS_APP`), nunca
  para o `config.json` do repositório (`comum.SO_DESTE_PC`). No instalado, tudo continua no `config.json` deste PC.
- **Corretor** (1.31.0, chave `automatico_corretor`, desligada): `problemas.py` tem as contas, o pedido ao Claude e o conserto de cada problema
  (funções puras); `corretor.py` mexe nos arquivos. Passos a mais no motor: olhar → consertar → medir → comparar → medir. Estado e versão
  anterior em `<projeto>\corretor\`. A versão com menos pontos de problema fica; empate volta para a anterior. Se um passo dele falhar duas
  vezes, o vídeo segue como estava (`Passo.desistir`). A tela Automático (`prontos.js`) esconde só o vídeo que ainda pode mudar (`Motor.corrigindo`). Voltar é uma
  fase própria (`voltando`), gravada antes: se cair ou o vídeo estiver aberto num player, `terminar_voltas` acaba depois. Os episódios de uma
  live dividem o `edicao.json`, então são consertados um por vez. Publicar passa por `Motor.vai_publicar`. `efeitos_desligados` no corte
  é o que ele desligou. De ponta a ponta: `testes/test_ponta_a_ponta_corretor.py`.
- **Aprender com referências** (1.31.0, chave `aprender_ligado`, desligada; `app/aprendizado/`): `medir_referencia.py` mede a imagem e o som
  (numpy, sem OpenCV); `ler_referencia.py` faz um pedido ao Claude por vídeo e valida a resposta; `tecnicas.py` é a lista fechada, com a
  faixa de cada uma: só fica o que a medida **e** o Claude viram na mesma hora, e o número é sempre o da medida; `conhecimento.py` junta
  (contas puras); `estudo.py` é o processo (`python -m aprendizado.estudo`); `na_fila.py` liga ao motor, depois de toda a edição.
  Pastas: `<pasta de trabalho>\aprender\` (os vídeos) e `\aprendizado\` (`referencias.json`, `conhecimento.json`, `fora_da_lista.json`; a fala e
  os quadros só em `_temp`, apagados no fim). Nada escrito ou dito no vídeo entra em pedido de edição. O acerto das medidas:
  `python testes/amostra_referencia.py`.
- **Usar o que aprendeu** (1.31.0, chaves `aprender_aplicar` e `aprender_testar`, desligadas):
  - `aplicar.py` diz onde cada técnica entra (`NO_SHORT`, `NO_LONGO`) e as frases dos pedidos, sempre nossas, só com o número variando.
    Ordem: o que o dono mexeu > `config.json` que ele mudou > aprendizado > padrão. `DO_CONFIG` e `DO_CATALOGO` são os padrões de fábrica: valor
    diferente deles = o dono mudou. **Mudou um padrão no `config.json` ou no `efeitos_video.json`? Mude lá também** (um teste confere).
  - Short: `texto_final.escrever` decide antes de pedir os textos e guarda em `corte["aprendizado"]`; `plano_visual` e `audio_short` leem de lá.
    Episódio: `edicao.json["aprendizado"]`, gravado quando a edição nasce; `pedido_edicao.montar_plano` e `costura.material` usam `por_cima`.
    Série: só as frases, em `aprendizado_serie.para_o_pedido`. `aprendizado_usado.json`, na pasta do projeto, diz o que cada vídeo usou.
    `avaliar.py` e `juiz.py` ficam de fora de propósito: a régua é uma só.
  - `testes_no_canal.py` sorteia e decide, chamado por `canal/aprender.depois_da_coleta`. `aprendizado\testes.json` tem o que está em teste e o que o
    dono desfez; `tecnicas_do_canal.json`, na pasta do canal, o que os números disseram (some se o canal for desligado, `guarda.DO_YOUTUBE`).
  - `sinais.py` guarda descarte e mudança do dono em `automatico\sinais.json`. `corte["trecho_do_studio"]` é o trecho como o Studio deixou, para saber
    o que o dono mexeu. A mesma mudança em 5 Shorts vai para `aprendizado\do_dono.json`.
  - Gravar qualquer um desses arquivos: dentro de `estudo.gravando()` (trava entre processos) e lendo com `estudo.ler_para_gravar`. Conta demorada
    fica fora da trava, e `_guardar` respeita o que o dono mexeu enquanto isso.
  - `refazer.py` prepara as cópias da comparação `--conhecimento`.
- **Fechar, atualizar, excluir**: `Motor.vai_fechar()` antes de parar tudo; um clique do dono reserva o projeto por 10 s, e o Excluir até acabar.
- **Segunda janela do Studio**: só mostra a fila; mexer nela é recusado, para não escrever por cima da primeira.
- **Sem limite do Claude**: `claude_local.esperar_o_claude` faz o passo automático parar em vez de seguir com o plano B.
- **Regra dura**: nada em `app/automatico/` posta, agenda, dá o sim pelo dono ou mexe em outro programa. `testes/test_automatico_regras.py`
  lê o código e barra. De ponta a ponta, com quedas no meio: `testes/test_ponta_a_ponta_automatico.py`.

## Séries no automático (`docs/PLANO SERIES.md`)
- **Pedido** (`nucleo/pedido.py`, `<projeto>\pedido.json`): o que o dono respondeu antes de editar. `valendo(pasta)` é por onde o resto pergunta:
  `None` = projeto sem pedido ou chave `pedido_ligado` desligada, e tudo funciona como na 1.31.5. `faltam()` diz os campos sem resposta;
  `confirmado_em` só é gravado pelo clique do dono. `lembrar`/`da_serie` guardam as escolhas no perfil da série.
- **Categorias** (`videos_longos/categorias.py`, números em `padrao/categorias_jogo.json`): `regras_do_projeto(pasta)` devolve a predefinição "longo"
  com os mínimos da categoria por cima (um mínimo só sobe) e é a **única** fonte das regras: `analisar`, `versoes`, o editor
  (`interface_web/cortes.py`), `gerar_compilacao` e o corretor. "Enxuto" e "Cortar mais" partem da predefinição, porque são pedido do dono.
- **Em `decidir_cortes.rotulos`**, com categoria: o que nunca sai nem ganha rótulo, menu e tela parada são contados separados, tela escura só
  conta parada e muda, e o menu vale até a última foto em que foi visto.
- **`tem_pedido`** entra na edição só na memória (`pedido_edicao.marcar_pedido`) e desliga o corte de pausas da fala.
- **Imagem parada** com categoria é movimento abaixo de `categorias.PARADA` (0,002). Usar uma lista de menu dá cerca de 0,005, e isso é jogo.
- **Tela "Novo vídeo"** (`web/novo_video.js` + `interface_web/novo_video.py`): a tela só desenha; `pedido.campos/faltam` dizem o que falta, no botão e
  no servidor. `Motor.confirmar` é o único lugar que grava `confirmado_em`. Item com `do_dono` anda mesmo com a edição automática desligada; item sem
  confirmação só faz a cadeia "base" (juntar e transcrever) e aparece em `estado()["conferir"]`. Corretor e Shorts são por item. A ponte só tem
  `novo_video_preparar`, que não confirma.
- **Projeto que já existe:** `passos.da_para_refazer` recusa se há edição do dono ou episódio gerado; se não há, `reanalisar` refaz a análise.
- **Observação do dono:** `pedido.para_o_claude(pasta)` entra nos pedidos ao Claude como dado, dentro de `<observacao_do_dono>`.
- Testes: `testes/test_novo_video.py`, `testes/test_series_pedido.py` e, com ffmpeg, `testes/test_ponta_a_ponta_series.py`.
- **Olhar a live** (`autoedit/olhar_live.py`; chave `olhar_live`, desligada; só com pedido de episódio confirmado): na etapa 5, no lugar de
  `classificar_cenas`. Passada larga (`olhar_a_cada_s`) e fina (4 s nas bordas, até 15% da live) → `analise\acontecimentos.json`, que cobre a live
  inteira; o `cenas.json` sai dele. Respostas pela metade ficam em `acontecimentos_respostas.json`. Teto: `olhar_max_mosaicos`, 75% para a larga.
- **Presença** (`autoedit/presenca.py`): câmera parada → 3 fotos por candidato → `analise\presenca.json`. As fotos ficam em
  `DADOS_APP\fotos_da_analise\` só durante o pedido; `limpar_sobras()` apaga as de processo morto (ao abrir, ao parar e antes de cada análise).
- **Avisos na fala** (`autoedit/avisos.py`): `padrao/avisos_saida.txt` + o da pasta de trabalho. É um sinal, nunca um corte.
- **Decidir a série** (`autoedit/decidir_serie.py`): só contas. `decidir(m)` → cortes com motivo, sinais e `teria`; `com_serie` junta com as
  sugestões da análise. `serie_modo` = `marcar` (tudo fica no vídeo) ou `cortar`. Quem nunca sai (`protegidos`) é tirado de todo corte num lugar só.
  O farm que saiu vira cartão na costura (`cartoes_do_farm`). `divisa` escolhe onde dividir live de mais de 3 h.
- **"Eu teria cortado"** (`interface_web/prontos_serie.py`): Certo e Errado → `configuracoes\respostas_dos_cortes.json` e um caso no kit
  (`qualidade/kit_cortes.py`, `configuracoes\kit_cortes\<projeto>.json`). `python -m qualidade.kit_cortes --conferir` mostra se passou nas metas.
- **Zoeira e memes:** `efeitos_video.ZOEIRA` são multiplicadores dos tetos; `roteiro_melhores.config_do_projeto` aplica o nível no roteiro, na
  revisão e no render. Os tipos `meme`, `falha` e `whip` ficam em `EFEITOS_ZOEIRA`, fora de `EFEITOS` (que a tela usa). O roteiro escolhe a categoria e
  o instante; `nucleo/memes.Escolha` escolhe o arquivo; `imagem_melhores.enfeitar` acha o lugar; `render_melhores` põe no vídeo.
- **Cortes melhores:** `roteiro_melhores.cortes_melhores`, só com pedido confirmado; só esticam. `python -m qualidade.comparar --cortes --serie "nome"`
  gera o teste cego.
- **Aprender com o dono** (`aprendizado/sinais_longo.py`): `analise\decisoes_serie.json` é a foto do que o Studio decidiu; ao postar, compara com o
  `edicao.json`. Sinais e ajustes em `aprendizado\series_sinais.json` e `series.json`. Entra em `categorias.regras_do_projeto` e em
  `decidir_serie.material`. Só muda números; os protegidos e as travas continuam valendo.

## Melhores momentos de série (1.20.0)
- **Lista limpa** (1.31.5): `projetos.so_fonte(info)` = `fonte_baixada` sem edição nem episódio. A tela Vídeos longos esconde esses
  (`TelaProjetos.visiveis` em `telas.js`); a lista de `/api/lista` e "Liberar espaço" continuam com todos.
Plano completo nas fases da 1.20.0 (CHANGELOG). O diagnóstico do jeito antigo está em
`docs/relatorios/DIAGNOSTICO-1.20.0-fase0.md`.
- **Por que existe:** o "Juntar partes" + versão "Melhores momentos" tratava a playlist como uma live só e misturava
  intro, despedida e outro de todos os episódios. Aqui cada episódio é uma **fonte separada**.
- `videos_longos/serie_melhores.py`: projeto `shorts\<Série> - melhores momentos\` com `projeto.json`
  `{"tipo": "melhores_serie", "serie", "perfil", "pasta_playlist", "top10", "fontes": [{arquivo, ep, titulo_ep,
  duracao, projeto, fim_util}]}`. A pasta da playlist é a da skill (`01 - título.mp4`; o `(completa).mp4` é
  ignorado); número e título saem do nome (`juntar.episodio_do_nome` / `titulos_limpos`).
- Cada episódio é um projeto leve `shorts\<nome do arquivo>\` (`projeto_do_episodio`: mesmo nome + mesmo tamanho =
  o mesmo episódio, aproveita; tamanho diferente = `" (2)"`). O preparo (`preparar_episodio`) transcreve se falta,
  acha o outro do canal no fim (`outro.achar_no_fim`: correlação da envoltória de volume dos últimos 40 s com a do
  `outro\`; não achou = últimos "outro + 2 s" e aviso) e marca as frases inventadas pelo Whisper
  (`autoedit/alucinacao.py`). Fica em `analise\episodio_serie.json` (cache: vídeo, outro e transcrição).
- `videos_longos/perfil_serie.py`: perfil por série (jogo, gênero, palavras de intro/despedida, clima da música,
  duração alvo, Top 10, modelo de título, cor de destaque). Série nova copia o padrão
  (`padrao/perfil_serie_padrao.json` + `perfis_series\_padrao.json`). **Legenda na imagem é só dos Shorts** (1.31.1): não
  existe opção para ligar no vídeo longo.
- O `juntar` grava `<vídeo final>.partes.json` (`[{arquivo, ep, titulo, inicio, fim}]`); o Transcrever copia para o
  `projeto.json` (`partes`) e escreve `[=== EPISÓDIO N: título ===]` na transcrição para o Claude.
- A transcrição guarda `nsp` (no_speech_prob) e `lp` (avg_logprob) por segmento (filtro de alucinação).
- Ponte: `melhores_momentos_serie` (`fazer: "analisar"`: preparo + zonas + momentos + roteiro) roda `python -m videos_longos.serie_melhores` e grava o
  andamento em `automacao\resultados\<projeto>.json`.
- `autoedit/zonas.py` (Fase 2): zonas proibidas `analise\zonas.json` `{versao, zonas: [{inicio, fim, tipo, fonte,
  confianca}], episodios}` (tipos: intro, despedida, outro, alucinacao, menu...). Intro só encostada no começo do
  episódio, despedida só no fim; outro de cada episódio pelo preparo ou, no vídeo juntado, por correlação. Calculadas
  em `analisar._etapas_longo` e no `serie_melhores.analisar`. `melhores_momentos.escolher` usa `zonas.encaixar`
  (recua a borda, some se < 12 s) e não junta momentos por cima de zona. **`zonas.da_fonte(pasta)`** (1.21.0) é o que o
  render, a revisão e o roteiro leem: as da live inteira mais as que a triagem do ano achou (`analise\zonas_janelas.json`),
  porque live já transcrita tem os dois arquivos. Melhores/Resumão não têm protegidos
  (`trechos.VERSOES_SEM_PROTEGIDOS`): vale para versões, plano do episódio, editor e servidor da interface.
- `autoedit/momentos_v2.py` (Fase 3): um pedido ao Claude por episódio (`mm_modelo_momentos`) com a transcrição,
  os 30 maiores picos do `som.json` (medido sem o VAD se falta), as zonas da regra, jogo/gênero do perfil e as seções
  B3 e B4 do `docs/MANUAL MELHORES MOMENTOS.md` (lido do arquivo: `secoes_do_manual`; o instalador leva o manual).
  `validador(duracao, zonas)` confere arco, duração, zonas, sobreposição e listas (o `pedir_json` pede de novo).
  Os `trechos_nao_usar` viram zonas (`zonas.calcular(..., trechos_nao_usar)`). Saída `analise\momentos_v2.json`
  `{ep, momentos: [{id "ep03_01", inicio, pico, fim, nota, tipo, clima, titulo, contexto_tela, tentativas,
  reacao_forte, progresso, por_que}], trechos_nao_usar, fonte}`. Sem o Claude (ou se ele falhar): `pelos_sinais`
  (volume + energia da voz, não quantidade de fala). O `serie_melhores.analisar` marca até 2 episódios juntos.
- **Quantos momentos pedir** (1.21.0): `momentos_v2.por_hora(min_por_hora)` = de 1,6 a 2,2 vezes o que cabe no vídeo
  (momento típico de 40 s; nunca menos de 6 a 10). `_ainda_vale`: os momentos guardados servem se foram pedidos pelo menos
  tantos por hora quanto agora. Duração escrita no perfil sobe esse número (`serie_melhores.config_da_marcacao`).
- `videos_longos/roteiro_melhores.py` (Fase 4): `duracao_alvo` (horas de gameplay fora das zonas × `mm_min_por_hora`,
  limitado pelo material de nota ≥ `mm_nota_minima`, piso `mm_piso_min` só com material, `mm_teto_parte` → partes),
  `pre_selecionar` (melhor de cada episódio se for bom, depois por nota até 2× o alvo; `tetos_por_episodio` pelo tamanho
  de cada um, `mm_por_ep_max` e `mm_teto_por_ep`), `quem_abre` (o 1º momento de nota 8+ do episódio), `leve` (sem
  progresso **e** nota < 8; no máximo 1 a cada 4 do bloco), `dividir_em_partes` (episódios seguidos), `pedido` (regras B1/B2/B6/B7/B9, `mm_modelo_roteiro`),
  `validador` e `pelo_studio` (sem o Claude). `montar` grava `<projeto da série>\roteiro.json` `{fonte, duracao,
  partes, candidatos, ordem, blocos, climax, efeitos, musica, top10, titulo(_en), descricao(_en), capitulos,
  thumbs, shorts, linha_do_tempo, duracao_video, avisos}`. **A ordem do roteiro vale** (o render não reordena).
- `videos_longos/duas_duracoes.py` (1.21.0): a mesma série em duas durações para o dono escolher assistindo.
  `render_melhores … --comparar` faz também o vídeo `curta` (mesmo roteiro, 2 min por hora, peças iguais aproveitadas).
  Com `completo` e `curta` no `melhores.json`, o passo do projeto é `serie_escolher` e nada é publicado; `escolher()` deixa
  só a escolhida (com o id `completo`), leva a outra para `episodio\antigos` e acerta o `roteiro.json` (dá para desfazer).
  "Usar nas próximas" grava `mm_comparar_duracao: false` e, se for a curta, `mm_min_por_hora` e `mm_piso_min`.
- **O que ficou de fora** (1.21.0): `roteiro_melhores.anotar_analise` guarda em `roteiro.json["analise"]` os avisos da análise e os
  episódios ou lives que não entraram; a tela (`serie._avisos`) e o `checklist` mostram. `serie_melhores.numeros_repetidos`
  barra dois vídeos com o mesmo número (`criar`, tela e ponte).
- `autoedit/bordas.py` (Fase 5): borda de momento na fronteira de palavra ou silêncio (`Pausas` + busca binária).
  Já numa pausa: fica (setup/reação sem fala é jogo), a 0,05 s da palavra; no meio da fala: a pausa a até 1 s; sem
  pausa: estende até 8 s; mais que isso, só até a ponta da palavra. Usado no `momentos_v2`, nas versões Melhores e
  Resumão (`versoes._nas_fronteiras`) e nos cortes `fora_melhores` de um `edicao.json` já gravado
  (`pedido_edicao._melhores_nas_fronteiras`). `melhores_momentos.escolher(divisas=)` não junta episódios diferentes
  (`zonas.divisas`). Predefinição `melhores` ("Melhores (TV)") para dentro de cada momento. 1.21.0: `para_dentro` (a ponta que
  uma zona empurrou anda só para dentro do momento, até uma pausa), `divisa` (dois vizinhos que se cruzaram ao procurar pausa:
  um ponto só para os dois) e `na_ponta` (fim ou começo da palavra em que o tempo caiu).
- `videos_longos/transicoes.py` + `padrao/identidade_melhores.json` (Fase 6): identidade do canal (o perfil só troca a
  cor de destaque), textos `.ass` da cartela e do selo e filtros das emendas (`seco`, `lcut`, `whip`, `flash`).
- **Vídeo inteiro** (1.29.0, `videos_longos/video_inteiro.py`, `mm_video_inteiro`): as regras da série como um vídeo só (ordem do tempo,
  `juntar_cenas`, ritmo por clima, `janelas_da_musica`, o texto do pedido). `ligado(cfg, roteiro)` é falso na retrospectiva. O Top 10
  usa as cartelas dele (`cartelas` em `planejar`).
- `videos_longos/render_melhores.py` (Fase 6): `planejar` transforma o `roteiro.json` em peças (`cartela`, `trecho`,
  `emenda` = fim de A + começo de B com sobreposição; `final` = fim do último momento + o outro), cada uma em
  `_temp\pecas\<chave>.mp4/.wav` (cache pela chave;
  `.ok` = pronta, por isso continua de onde parou; antes de usar, `editar_episodio.pedaco_inteiro` confere se ela está mesmo
  inteira no disco), e junta com `editar_episodio.juntar`. O ffmpeg roda DENTRO da
  pasta das peças (o `.ass` vai só pelo nome: o `:` do disco quebra o filtro no Windows). Saída
  `video\<título>.mp4` + `melhores.json` (capítulos com os tempos finais). Selo no canto longe da câmera do episódio.
  **Regras das emendas (1.21.0):** o respiro depois do momento e o som que passa por cima do próximo param antes da próxima
  palavra, zona, outro ou começo do momento seguinte (`_livre`; sem espaço = corte seco); a transição para o outro só começa
  depois da última palavra (`_peca_final`; se falta imagem, o último quadro fica parado); cada peça acaba num quadro inteiro e a
  seguinte começa exatamente ali (`_em_quadros`), senão a emenda estala. Quadro parado é guardado em `.pgmyuv` (`QUADRO`): num `.png`
  a cor de gravação real (bt709) muda. Quem mudar isso: rodar `test_palavras_no_video.py`.
- `videos_longos/mixagem_longo.py` (Fase 7): `mapa` / `no_video` / `palavras_no_video` levam os tempos do episódio para
  o vídeo final; `janelas_pontuais` / `janelas_da_cama` decidem onde a música toca; `escolher_faixas` qual faixa;
  `gravar_trilha` escreve a trilha num `.raw` temporário, um minuto de cada vez (`MUSICA_BLOCO`); `finalizar` mede, dá um ganho só, limita e confere.
  O nivelamento por momento é em `render_melhores.nivelar` (medidas em `_temp\pecas\volumes.json`). O episódio normal
  usa `finalizar` por `editar_episodio.som_no_volume_final`.
- `videos_longos/imagem_melhores.py` (Fase 8): `tentativas` e `janela_lenta` mudam a duração, então entram no
  `render_melhores.planejar`; `enfeitar` põe `fx` e `textos` nas peças depois (contando os tetos no vídeo final), por
  isso entram na chave do cache. `filtros` monta câmera/zoom; `ass_textos` o `.ass` da peça (`<peça>_t.ass`);
  `gravar_legendas` escreve `<título>.pt.srt` e `.en.srt` (o inglês só é pedido de novo se o português mudou).
- `videos_longos/kit_serie.py` (Fase 9): `videos` tira do mesmo `roteiro.json` o completo (ou `completo_1`,
  `completo_2`) e o `top10`; `sugerir_shorts` guarda as sugestões em `analise\shorts_sugeridos.json` do
  episódio (`video_relacionado` = projeto da série; `rascunhos.link_dos_shorts` usa isso); só viram Short depois da nota; `thumbs` tira os quadros. `render_melhores.gerar` faz todos (ou `--so
  completo|top10`) em `episodio\` e grava `melhores.json` = `{videos, thumbs, shorts, avisos, assinatura}`; a
  `assinatura` diz se o roteiro mudou depois de gerar. A peça `final` é o fim do último momento + o outro. Publicação:
  `rascunhos.rascunhos_da_serie` (o `id` do vídeo vira o `episodios_publicados` do `projeto.json`).
- **Telas (Fases 10 e 11):** `interface_web/serie.py` (ações `serie_*`, chamadas por `extras.executar`) + `web/serie.js`
  (entra na classe `Janelas`). As mudanças são contas puras em `videos_longos/revisao_serie.py`: `mudar` devolve um
  roteiro novo, `refazer` arruma o que depende da ordem (blocos, capítulos, Top 10, efeitos, música), `gravar` guarda o
  de antes em `desfazer`, `checklist` confere o manual. `roteiro.json` ganhou `ordem_original`, `revisado`, `motivos` e
  `desfazer`. Analisar de novo (1.21.0) grava por `roteiro_melhores.gravar`: se o dono tinha revisado, o roteiro dele inteiro
  vai para o `desfazer` (`por_cima_do_revisado`); `serie_analisar` responde `perguntar` e só roda com `mesmo_assim`. Fila: `serie_melhores --fila <arquivo>` (a tela grava `automacao\fila_series_*.json`, apagado no fim).
  Série de projetos: `fontes[].arquivo` é o caminho inteiro e `pasta_playlist` fica vazia.
- `videos_longos/aprendizado_serie.py`: `registrar` (chamado pelo render; gerar de novo troca o registro da série),
  `resumo` (vai em `perfil["aprendizado"]` para os dois pedidos), `pedido_retencao` / `aprender_retencao`
  (`retencao.json` na pasta da série → `quedas`). O resumo muda o pedido, mas não refaz momentos já marcados.
- Testes: `testes/test_1_20_0.py`, amostra `testes/amostra_playlist.py`, medição `testes/medir_playlist.py`,
  `testes/test_palavras_no_video.py` (cada palavra é um tom: mede no `.mp4` pronto quais tocaram inteiras, quais repetiram e se
  algo das zonas passou) e `testes/test_azares.py` (vídeo trocado, sem som, nomes de jogo iguais, analisar de novo).

## Retrospectiva do ano (1.21.0)
É um projeto `melhores_serie` com `"modo": "retrospectiva"`: usa o motor, a revisão, a geração e a publicação da série. O que
muda está em dois arquivos. As retrospectivas antigas (`"tipo": "compilacao"`, `compilacao.py`) continuam abrindo.
- **`videos_longos/retrospectiva.py`** (as lives e o projeto): `lives_do_pc(pastas)` acha as lives dos projetos, da pasta
  `videos` e das pastas que o dono escolher (as partes de uma live juntada, o "(completa)" da playlist e as cópias aparecem
  uma vez só), com `data` (`data_da_live`: anotada → nome do arquivo → publicação → dentro do vídeo → arquivo no Windows;
  só as quatro primeiras são `data_certa`) e `jogo` (`jogo_da_live`: anotado → série → nome do arquivo → pasta). `criar` grava
  `projeto.json` com `ano`, `agradecimento` e `fontes` em ordem de data (`ep` = a posição da live no ano, `jogo`, `data`,
  `rotulo` "Hytale · março"; `rr.nomes_curtos` não deixa dois jogos com o mesmo nome no selo). Uma live sem projeto fica em `<projeto>\_fontes\<nome>\` (`rr.PASTA_LEVES`): não aparece nas
  listas e não vira Short. `analisar` (processo `python -m videos_longos.retrospectiva <pasta>`) chama a triagem
  (`triagem.triar`), junta os momentos e monta o roteiro. `serie_melhores.analisar` desvia para cá.
- **`videos_longos/roteiro_retrospectiva.py`** (o roteiro): cada momento tem `bloco_jogo` (o jogo dele) e `bloco` (onde ele
  está: `N_ABERTURA` 0, o número do jogo, `N_TEMA` 1001+ ou `N_FINAL` 2000). `sem_repetidos` acha a mesma cena em dois
  arquivos (live e episódio dela) pela fala. `duracao_alvo` = metade do material bom, entre `mm_retro_min` e `mm_retro_max`,
  com `mm_retro_teto_jogo` por jogo. `pre_selecionar` → `pedido` + `validador` (Claude) ou `pelo_studio` (sem ele). `montar`
  grava o `roteiro.json` no mesmo formato da série, com `modo`, `agradecimento`, `blocos_base` e `blocos[].papel`
  (`abertura`, `jogo`, `tema`, `final`).
- **No motor da série:** `roteiro_melhores.bloco_de` / `rotulo_de` são a chave: na série o bloco é o episódio e o selo é
  "EP 3"; na retrospectiva, o bloco e "Jogo · mês". `render_melhores._formato` faz um vídeo só de gravações diferentes (o
  maior tamanho até 1080p, o FPS com mais tempo de vídeo) e `area_na_tela` leva a câmera de cada live para o lugar certo.
  A peça `fim` é o agradecimento por cima do último quadro, seguido do outro. Emenda entre duas lives = dois selos (`ep_b`).
- **Revisão:** `revisao_serie.mudar` só deixa o momento ir para um bloco que combina (`_pode_ficar`); tirar o último de um
  jogo tira o bloco, e pôr de volta recria. `checklist` = `_itens_da_serie` ou `_itens_do_ano`.
- **Telas:** `interface_web/retrospectiva.py` (ações `retro_lives`, `retro_pasta`, `retro_estimar`, `retro_nova`) +
  `web/retrospectiva.js` (a janela de criar). A revisão é a `web/serie.js`. Ponte: `retrospectiva_do_ano`.
- Testes: `testes/test_retrospectiva.py` (o lento gera um vídeo de verdade com três jogos em tamanhos diferentes).

## Qualidade de vídeo (desde a 1.21.0)
O plano, as decisões e as medições ficam em `docs/PLANO QUALIDADE.md`. Aqui fica só como o código funciona.
- **Catálogo de efeitos** (`nucleo/efeitos_video.py` + `padrao/efeitos_video.json`): `catalogo()` junta o que vem no app com o
  que o dono mudou (`efeitos_video.json` das configurações, só os campos mudados; `salvar`). `aprovar(pedidos, contexto,
  catálogo, produto)` decide quais entram: dois sinais de acordo (`sinais`: som, fala, tela, marcador; o marcador vale por
  dois), nada em cena de violência, distância mínima e tetos contados no vídeo final. `sons_dos_efeitos` escolhe os sons fora
  da fala. `montar(tipo, início, ...)` devolve o efeito com **todos os números resolvidos** (vai na chave do cache da peça) e
  `grafo(entrada, saída, lista, L, A, fps)` escreve o pedaço do `-filter_complex`.
- **Por que `perspective` e não `zoompan`:** o `zoompan` anda de pixel em pixel e treme; o `perspective` trabalha com fração de
  pixel e só gasta processador na janela do efeito. O `zoompan` ficou só na cartela, com a imagem no dobro do tamanho.
- **Como o zoom acaba:** `saida` (segundos) volta macio; sem ela, corte seco, que é o certo nos zooms fortes. Se o efeito acaba junto
  com a peça, não há volta. Número fora da faixa ou texto no arquivo do dono volta ao valor de fábrica (`_na_faixa`).
- **Câmera parada** (`fixa`): quando o foco não é o rosto, a cópia que cresce tem a câmera apagada (`delogo`) e a câmera
  original entra por cima. Desliga com `geral.camera_fixa`.
- **Cor só com filtro YUV** (`eq`, `hue`, `chromashift`): os de RGB convertem a peça inteira. A vinheta é uma máscara pequena com
  o claro no foco, porque o filtro `vignette` escurece os cantos, que é onde fica a câmera.
- Medir: `python testes/medir_zoom.py`. Testes: `testes/test_efeitos_video.py`.

### Pronto para publicar? (1.25.0)
- `publicacao/medir_video.py` (processo): mede com `qualidade/medidas.py` e pede ao Claude para olhar 4 quadros dos 7 primeiros segundos
  e a thumb (até 6 vídeos por pedido). Guarda em `configuracoes\conferidos\` com o tamanho e a data do vídeo (60 dias).
- `publicacao/conferencia.py` junta tudo em itens `{grupo, ok, para, texto, detalhe}`: `ok` None = só o dono sabe; `para` = precisa de
  “Publicar assim mesmo”. Série e retrospectiva reaproveitam o `revisao_serie.checklist`. O que é parado de propósito vem de
  `qualidade/lado.py` (Shorts e séries) e do `mapa` do `episodio.json`.
- “Já publicado” usa a tabela de usos do banco de momentos (`banco_momentos.publicados`, só o que tem link) e separa mesmo formato do
  outro: Short tirado de um episódio é normal, Short tirado de Short não.
- Tela: `interface_web/conferencia.py` e `web/conferencia.js`, dentro de Revisar antes de publicar. `paginas.confirmar_revisao` chama
  `conferencia.que_param`; a ponte mede antes de confirmar. Desligar: `conferir_antes: false`.
- **O que vale**: a medida só é gravada se o vídeo for o mesmo do começo ao fim; o que o Claude viu só vale para a thumb que ele viu
  (`medir_video.olhar_de`); sem o Claude, `tentou` segura novas tentativas por 12 h. O `NN_conferido.json` guarda de que trecho da live
  o Short foi feito (`edicao.trecho_usado`): diferente do `cortes.json` de agora = "gere de novo".
- **Preto e congelado** só param perto de uma emenda ou quando são compridos (`DO_JOGO`): curtos e longe devem ser do jogo.
- **"Assim mesmo"** só cobre as frases já mostradas naquela revisão (`paginas._perguntados`), na tela e na ponte.

### Studio ligado ao canal (`app/canal/`, 1.24.0)
- **Login** (`login.py`): OAuth de app instalado. O dono cria a própria chave no Google Cloud (guia `docs/LIGAR O CANAL.html`);
  o Google responde num endereço que só existe neste PC (`127.0.0.1`, porta sorteada) e só quem pediu consegue usar (PKCE +
  `state`). Permissões de leitura (`LER`); a de publicar (`PUBLICAR`) é pedida à parte. `situacao()` nunca leva chave.
- **Cofre** (`cofre.py`): credencial e autorização em `DADOS_APP\canal\*.cofre`, cifradas pelo Windows (DPAPI). Não passam pelo
  registro, pela tela nem pelo relato de bug (um teste procura as chaves em tudo o que é escrito).
- **API** (`api.py`): um pedido com novas tentativas, `EXPLICA` (erro do Google → frase para o dono), páginas e cota do dia.
- **Coleta** (`python -m canal.coletar`): `videos.py` (canal → playlist de envios → `videos.list` de 50 em 50; formato short, longo ou
  live), `numeros.py` (janelas de 3, 7 e 28 dias, só depois de fechadas + 3 dias de atraso; origem; curva de 100 pontos) e
  `alcance.py` (cliques na thumb: relatório em lote `channel_reach_basic_a1`). Grava a cada 10 vídeos e continua de onde parou.
- **Onde fica** (`PASTA_CANAL\canal`): `videos.json`, `numeros.json`, `alcance.json` (vêm do YouTube), `aprendido.json` (contas em cima
  deles), `anotados.json` (digitado pelo dono), `notas_dos_shorts.json` (as notas do Studio e o final de cada Short) e `pesos_aceitos.json`.
  **Regras da API** (`guarda.py`): título e descrição, 30 dias sem renovar; números, enquanto a autorização vale; desligou, apaga os
  quatro primeiros. As respostas da ponte com esses dados seguem o mesmo prazo.
- **Retenção** (`retencao.py`): `acontecimentos()` compara cada ponto com o ritmo dos vizinhos e separa `queda` (não voltaram), `pulo`
  (a curva afunda e sobe) e `pico` (sobe e volta ao normal). Só conta com 2,5% ou mais de quem assistia e gente bastante para não ser
  acaso. Medir com público inventado: a tabela está no plano, seção 7.
- **O que passava ali** (`partes.py`): Short = gancho/preparação/piada/final pela `NN_sugestao.json`; episódio = `mapa` do
  `episodio.json` × `analise/fala.json`; série = momentos do `melhores.json`; sem projeto, os capítulos da descrição.
- **Aprendizado** (`aprender.py`, roda no fim da coleta: `depois_da_coleta`):
  - `anotar_shorts` guarda a nota de 0 a 10 por critério de cada Short publicado (o corte leva `notas` e `avaliado_em`; o de copiar e
    colar, só `pontos`), para valer mesmo depois de o projeto ser excluído.
  - `dos_shorts()` decide a sugestão: `quem_acerta` cruza a **posição** de cada Short em cada critério com a posição no resultado
    (passou dos primeiros segundos, % assistida e o "assistiu em vez de deslizar" anotado), já descontada a duração, e um sorteio diz
    a chance de acaso. Conferência no 30º Short, no 50º, no 70º... (`MINIMO`, `DE_NOVO`): olhar todo dia até aparecer algo acharia
    efeito onde só há sorte. `aceitar`/`recusar`/`desfazer` mexem em `shorts_pesos_nota` e no `ajustes.json`. Depois de uma mudança só
    contam os Shorts **escolhidos** depois dela (o estoque não fala dela).
  - `medir` cruza quedas, pulos e picos com o tipo de trecho (`por_trecho`: observado × esperado pelo tempo) e com os momentos das
    séries (`das_series`, que o `aprendizado_serie.resumo` junta com o que foi lido a mão). `para_o_episodio()` só fala com 20
    episódios medidos e entra em `pedido_edicao.criterios()`.
  - Medido com público inventado: tabelas no plano, seção 7.
- **Contas do Studio** (`comparar.py`, quedas, `aprender.py`): só com `canal_contas: true`, a escolha do dono (os termos do YouTube
  sobre "métricas derivadas"); a tela marca como conta do Studio. `null` = a tela ainda pergunta.
- **Envio direto** (`canal/envio.py`, `python -m canal.envio [--teste]`; telas em `interface_web/envio.py`): processo separado que lê
  da fila os itens `enviando` com `modo: direto`, longos antes. **Nunca grava na fila**: deixa `envio.json` (o que já foi: `id`,
  `codigo`, `tamanho`, `feito`, `marcado`, `avisos`) e `resultado.json` no pacote, e `fila.conferir` lê. Ordem por vídeo: conferir se
  já está no canal (tamanho em bytes) → subir **privado sem data** → thumb → playlist (cria pública) → legendas → `videos.update` com
  a data, se ainda estiver no futuro. `_comecar` recusa qualquer coisa que não seja privada. O endereço de um envio pela metade vale
  como senha: só no cofre (`envios`). Um processo por vez: `nucleo/trava.py` prende `canal\envio.trava` (vale entre janelas do Studio);
  `_marcar` apaga o `resultado.json` antigo antes de pôr "enviando". `paginas.publicar` escolhe o jeito; o que tem `codigo` nunca vai para o Claude. `envio.vigiar`
  continua o que parou (2 vezes) e respeita o que o dono parou. Só liga com permissão e teste feito (`ajustes: publicar_envio`).
- **Embalagem** (`publicacao/embalagem.py`, processo separado; tela em `interface_web/embalagem.py` e `web/embalagem.js`): 5 títulos com
  `prova` (texto que tem que existir na fala que ficou no vídeo, nos momentos ou nos capítulos), resumo e 3 thumbs (`thumbs.py`, só
  quadros do vídeo), em `<projeto>\embalagem\<id>\`. A thumb escolhida vira `escolhida *.png`, que "Fazer outras" não troca. `revisor.py`
  é só código (sem Claude): `do_item` dá os avisos da revisão; nível `para` faz o `confirmar_revisao` devolver `perguntar` até vir
  `assim_mesmo`. `thumbs_usadas.json` guarda o desenho (24x14 em cinza) das que foram para o YouTube, para avisar de parecida.
- **Tirar da revisão** (`paginas.tirar_da_revisao`, ação `revisao_tirar`): só tira da lista ou, nos vídeos de `melhores_serie`, manda o
  arquivo para a Lixeira. O projeto conta os vídeos que existem no disco, então o `melhores.json` não muda.
- **Calendário** (`web/calendario.js`): qualquer `<input data-calendario>` com `DD/MM/AAAA HH:MM` abre ele ao clicar.
- **Jeito do canal** (`publicacao/jeito_do_canal.py`): exemplos de títulos e de começos de descrição que entram em todo pedido que cria
  esses textos (`criterios()`, `roteiro_melhores.pedido`, retrospectiva, `embalagem`, `pacote_live`). Vêm do `canal\videos.json`; com menos
  de 5 longos lá, de `padrao/titulos_do_canal.txt`. `em_maiusculas()` diz ao revisor se título em maiúsculas é normal no canal. O modelo
  de título do perfil só vence o Claude se o dono escreveu um (`perfil_serie.titulos_do_dono`).
- **Links da série** (`publicacao/ligacoes.py`): o anterior e a playlist entram no rascunho quando a série muda (`series.aplicar`); o
  próximo entra pela correção dos antigos. O código das playlists fica nos ajustes (`playlists_do_canal`).
- **Correção dos antigos** (`canal/corrigir.py`): lê a descrição **na hora**, troca só o que o revisor conhece, guarda o texto de antes
  (30 dias) **antes** de mandar e devolve o `snippet` inteiro, porque o `videos.update` apaga o que não vier.
- **Pacote da live** (`publicacao/pacote_live.py`, em `configuracoes\pacote_live\`) e **acabamento** (`publicacao/acabamento.py`: tela
  final e Testar e Comparar, que a API não tem).
- **Que jogo gravar (1.25.0)**: `canal/jogos.py` (perguntas, pesos, `nota` com a faixa do que falta, `prever`, `anotar`, `acertos`) e
  `interface_web/jogos.py` + `web/jogos.{js,css}`. Fica em `canal\jogos.json`, é do dono e desligar o canal não apaga. Nenhum dado de
  API entra na nota (D56); `do_canal` só mostra como o vídeo foi, com as contas aceitas, e não grava.
- **Chat da live** (`canal/chat.py`, processo separado que `interface_web/canal.vigiar_chat` começa quando há live no ar): lê a cada
  30 s ou mais, deixa 3.000 da cota do dia de reserva e grava em `canal\chats\<live>.jsonl` só hora, autor sorteado e se riu.
  `chat_da_live.ler_chat` usa isso quando o projeto não tem `chat.jsonl`, casando pela hora no nome do vídeo do OBS. Só com `canal_chat` e
  `canal_contas`.
- **Hoje** (`hoje.py`): a lista do que fazer; não precisa do canal ligado. A tela relê de 25 em 25 segundos.
- **Testes sem internet:** `testes/google_de_mentira.py` responde como o Google e confere o que o Studio mandou.

### Sinais da live: som, marcas e chat
- **`autoedit/eventos.py`** escuta a live (modelo CED-tiny pelo `sherpa-onnx`, baixado da página oficial para
  `DADOS_APP\modelos`) e grava `analise\eventos.json`: risada, grito, susto, silêncio e silêncio que estoura.
  `transcricao_com_marcas(pasta)` devolve a transcrição com `[RISADA 3s]`, `[GRITO]`...
- **`autoedit/marcador.py`** lê as marcas feitas durante a live: capítulos do vídeo (OBS em MP4 híbrido), `<vídeo>.marcas.txt`
  ou `marcas.txt` (posição no vídeo ou hora do relógio, quando a hora de início é certa). Cache em `analise\marcas.json`.
  `janela(marca)` diz o trecho que ela aponta (a pessoa aperta **depois** do acontecimento). É o sinal de maior peso. O
  `juntar.py` passa as marcas das partes para `<vídeo juntado>.marcas.txt` e tira os capítulos do ffmpeg, que copiaria os da
  primeira parte que tiver, no tempo errado.
- **`autoedit/chat_da_live.py`** acha os picos de mensagem e de risada em `<projeto>\chat.jsonl` (`{"t", "autor", "texto"}`),
  descontando o atraso do chat. Sinal fraco. O resultado não guarda quem falou nem o que falou. A coleta ainda não existe.
- **`autoedit/pistas.py`** leva as marcas e o chat para quem escolhe momentos (`momentos_v2.marcar` / `marcar_janelas` e
  `melhores_momentos.classificar`): `ler` → `para_o_pedido` (o texto) e `assinatura` (marca nova refaz a escolha; sem marca
  nenhuma, o que estava guardado continua valendo). `completar` garante que toda marca do dono tem momento: o que já a cobre
  ganha `"marcado": true` e nota de pelo menos 8; marca sem momento vira um novo (`"fonte": "marca"`), sem entrar nos vizinhos
  nem nas zonas proibidas. O roteiro mostra `MARCADO PELO DONO` ao Claude.
- As marcas do detector entram na transcrição do pedido (`momentos_v2.com_marcas`). O `serie_melhores` escuta cada episódio
  antes (`_ouvir`); se o detector falhar, a série segue com um aviso.
- `momentos_v2.volumes_guardados` acha o volume que qualquer análise já mediu (som.json do vídeo ou da versão leve, ou o do
  detector). O render usa ele (`render_melhores._sinais`).
- Guia do dono: `docs/GRAVAR NO OBS.md`. Testes: `test_eventos.py`, `test_marcador.py`, `test_pistas.py`; medir:
  `testes/medir_eventos.py`.

### Banco de momentos e triagem do ano
- **`autoedit/banco_momentos.py`** = `momentos.db` (sqlite3) na pasta de trabalho: tabelas `lives`, `momentos`, `usos` (em que
  vídeo cada trecho entrou), `desempenho` (para os números do canal) e `meta`. A fonte da verdade continua sendo os JSON de cada
  projeto: `guardar_projeto(pasta)` relê tudo dele e nunca dá erro para quem chamou; `refazer()` reconstrói o banco (na primeira
  consulta ele se refaz sozinho). Quem alimenta: `analisar`, `preparar_fontes`, `momentos_v2.marcar` e `marcar_janelas`.
  Consultar: `consultar(ano, jogo, serie, nota_min, tipos, limite, so_com_video)` e `resumo()`; na linha de comando,
  `python -m autoedit.banco_momentos --resumo` ou `--refazer`. `momentos_do_projeto(pasta)` = tudo o que já foi escolhido de uma
  live, sem banco.
- **`videos_longos/triagem.py`** (só a retrospectiva usa): `estimar` (a conta do tempo, antes de criar) e `triar`. Passos: escuta
  todas as lives → pontos (marca do dono 1; escolha antiga 0,55 a 0,95; som; chat 0,25) → janelas com folga
  (`triagem_folga_antes_s`/`_depois_s`), com cota por jogo e por live até `triagem_teto_horas` → transcreve só as janelas
  (`transcrever.transcrever_janelas`) → `momentos_v2.marcar_janelas`. Live já analisada entra com os momentos dela. Guarda por
  live em `analise\triagem.json` e `momentos_janelas.json`; a pasta leve fica em `<retrospectiva>\_fontes\<live>\`.
- Testes: `test_banco_momentos.py`, `test_triagem.py`, e `test_retrospectiva.py` (da lista de lives ao roteiro).

### Codificador de vídeo (`nucleo/codificador.py`)
- A escolha é NVIDIA → Intel → processador, sempre depois de um teste de verdade no tamanho do vídeo que vai sair. Quem
  renderiza refaz no `x264` a peça que falhar em qualquer placa.
- A placa Intel só vale depois de medida **neste PC** (`python -m nucleo.codificador --medir <vídeo>`, ou o botão em
  Configurações): mesmo trecho no jeito de hoje e no `h264_qsv`, com SSIM, tamanho e tempo. O resultado fica em
  `DADOS_APP\codificador_intel.json`, separado para Shorts e vídeo longo. Chave `codificador_intel`: `medir`, `sempre`, `nunca`.

### Antes e depois (`app/qualidade/`)
- **`medidas.py`** separa **medir** (`medir(vídeo)` só devolve números: volume, pico, preto, congelado, clarões, silêncios,
  começo do som contra a imagem) de **julgar** (`julgar(medida, tipo, esperados)` diz o que bloqueia e o que só avisa).
  `esperados` = os trechos que são de propósito (cartela, congelar da piada, outro). Limites em `"qualidade"` no `config.json`.
  Vídeo com mais de 20 min vai no modo rápido: só os quadros-chave e a volta de cada emenda.
  `folha_de_quadros(vídeo, tempos, destino)` junta os quadros pedidos numa imagem.
- **`comparar.py`** pega o código da versão anterior (git com a etiqueta da versão ou, no app instalado, o zip do GitHub,
  guardado em `DADOS_APP\versoes\<etiqueta>`) e roda cada lado pelo `lado.py`, em processo separado, com `LOCALAPPDATA` e
  pasta de trabalho próprios. Só os `.json` e `.txt` do projeto são copiados; o vídeo original é só lido. Material novo =
  uma linha em `MATERIAIS` + uma função `contar_...` no `lado.py`.
- **Resultado** em `<pasta de trabalho>\qualidade\<data>\`: `resultado.html` (teste cego primeiro, depois lado a lado),
  `numeros.json`, `antes\`, `depois\`, `cego\`, `estado.json` (para continuar de onde parou). As cópias de trabalho vão para
  a Lixeira no fim; se deu erro, ficam. Se o `comparar.py` fecha, o `lado.py` e os ffmpeg dele param junto.
- **Kit ouro** (`kit_ouro.py`): `<pasta de trabalho>\configuracoes\kit_ouro.json`, **nunca no repositório**. Guarda o corte, a
  fala e a frase do dono, para continuar servindo de teste mesmo sem o vídeo. `conferir(nota)` diz se uma nota separa os bons
  dos ruins (1,00 = sempre; 0,50 = cara ou coroa). Na linha de comando: `python -m qualidade.kit_ouro --conferir`.
- A pasta `qualidade` só é importada quando um botão dela é apertado: um problema ali não pode parar os outros botões.
- Testes: `testes/test_qualidade.py` (os lentos comparam a 1.20.0 com esta cópia usando vídeos de mentira).

## Consertos da 1.34.0 que mudam regra
- **Cópia leve inteira ou nada:** só vale `proxy.mp4` que passa em `proxy.mp4_inteiro` (tem o índice `moov` e nenhuma caixa cortada). Cada processo
  grava em `proxy.gerando.<pid>.mp4` e troca no fim. Miniatura que falha não derruba a análise (`miniaturas_ou_nada`).
- **Cortar vence o "manter":** `EstadoEditor.cortar` abre espaço (`_abrir_espaco`) nos trechos manuais ou revisados que estão por baixo. A divisão
  com **D** na parte que fica existe só na tela, até apagar o pedaço.
- **Vídeo longo na fila de publicação:** `info["longos_na_fila"]` (só com `fila_itens`, ou seja, nas listas) deixa a etapa "Agendado" feita e o passo
  vira `na_fila`. Item com erro não conta: volta a pedir para publicar.
- **Dia com Short (1.34.1):** semana, tela Canal e dias livres usam `fila.com_os_do_canal()` = a fila mais `canal/videos.fora_da_fila` (o que está no
  `videos.json` e a fila não tem). Esses itens são só para olhar datas: nunca gravar.
- **Fila do Automático:** `Motor.tirar_da_fila` guarda a situação de antes e `voltar_para_a_fila` desfaz. "Postar todos" (`prontos.postar_todos`)
  só abre uma revisão com todos; quem confirma é o dono.
