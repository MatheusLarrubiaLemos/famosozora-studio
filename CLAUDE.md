# Instruções para o Claude neste repositório

- **Sem atribuição ao Claude:** não colocar "Generated with Claude Code", "Co-Authored-By: Claude", link de sessão
  nem nada parecido em commits, descrições de pull request, comentários ou qualquer outro texto do repositório.
- Escrever em português simples (o dono tem pouca experiência com código) e explicar o que mudou e por quê.
- Nomes e comentários do código em português; cada arquivo novo começa com um comentário dizendo para que serve.
- Toda mudança entra no `CHANGELOG.md`, na seção da versão em andamento.
- **O repositório é PÚBLICO: nada pessoal nele** (nome, e-mail, caminhos com o nome de usuário, chaves, senhas).
- **Bugs reportados pelo app — revisar antes de TODA versão nova:** o botão direito > "🐞 Reportar bug" do Studio
  abre issues no GitHub com a etiqueta `bug-do-app` e a marca `<!-- relato-do-app: bug-do-app -->` no texto
  (procurar pelas duas: a etiqueta só entra se existir no repositório). O relato traz versão, tela, vídeos
  selecionados, últimos cliques, erros e o fim do `studio.log`. Antes de mudar `app/versao.py` para lançar uma
  versão, ler as issues abertas com essa etiqueta ou marca, investigar e corrigir o que der; anotar cada conserto no
  `CHANGELOG.md` citando a issue e, depois de o dono aprovar, fechar a issue dizendo em qual versão saiu. O que não
  der para corrigir: explicar na issue o porquê. Fora desse momento, não precisa olhar as issues (a não ser que o
  dono peça).

---

# Conhecimento do projeto (memória para qualquer conversa nova)

Atualize esta parte quando mudar algo importante na estrutura. O detalhe "quero mudar X → abra Y" está no
`README.md`; os ajustes do `config.json` estão em `docs/COMO USAR.md` (seção 11).

## O que é
App de Windows (Python 3.12 + Tkinter) que transforma as lives de gameplay do canal em **Shorts** e em
**episódios editados** (vídeo longo) e agenda no YouTube pelo Claude do PC. Fluxo dos Shorts: transcrever
(Whisper) → o Claude escolhe os cortes (`cortes.json`) → gerar os Shorts (ffmpeg) → revisar legendas → publicar.
Fluxo do vídeo longo: transcrever → o Claude marca o que sai (`edicao.json`) → revisar → gerar o episódio → publicar.

## Dois jeitos de rodar
- **Instalado** (instalador `.exe` do GitHub Releases): existe `ferramentas\APP_INSTALADO`. Código em
  `<app>\ferramentas`, Python portátil em `<app>\python`, ffmpeg em `<app>\bin`.
- **Modo desenvolvedor**: `Studio (modo desenvolvedor).bat` → `build/preparar_dev.ps1` (cria `.venv`, baixa ffmpeg
  para `bin\`, bibliotecas da NVIDIA se tiver placa) e abre `app/main.py` com `pythonw`.
- `app/nucleo/comum.py` decide tudo: `FERRAMENTAS` (pasta do código), `PASTA_APP` (raiz), `APP_INSTALADO`,
  `PASTA_BIN` (entra no PATH).

## Onde cada coisa é gravada
- **`DADOS_APP`** = `%LOCALAPPDATA%\FamosoZora Studio`: `ajustes.json` (pasta de trabalho, última tela, playlists...),
  `logs\studio.log` (`nucleo/registro.py`), `temp\` (trechos para ouvir, instalador baixado), `bugs\` (cópia dos
  relatos), `modelos\falantes\` (modelos de voz), `gpu\` (bibliotecas NVIDIA do app instalado), `marcar_camera\`,
  `ultimo_video_juntado.txt` (o "Juntar vídeos" anota o vídeo criado; o Transcrever abre na pasta dele).
  No instalado também `configuracoes\`, `musicas\`, `efeitos\` (o que for acrescentado neste PC).
- **Configurações do canal**: no modo dev = `app/padrao/` (vai para o GitHub); no instalado = as de `padrao` + as
  deste PC por cima (`PASTA_CONFIG`). Arquivos: `config.json`, `pessoas.json`, `vocabulario.txt`,
  `correcoes.txt`, `censura.txt`. `carregar_config()` = padrões no código + `padrao/config.json` + o deste PC.
- **Pasta de trabalho** (`PASTA_CANAL`, escolhida no Studio; padrão `Documentos\FamosoZora`, descartável):
  `videos\` (lives), `shorts\<projeto>\` (um por vídeo), `outro\` (final dos episódios), `publicar\` (pacotes para o
  Claude publicar), `configuracoes\` (`fila_publicacao.json`, `lote.json`).
- **Projeto** = `shorts\<nome_seguro(nome do vídeo)>\`: `projeto.json` (vídeo, duração, `limpo_em`,
  `link_video_completo`, `episodio_publicado`), `transcricao.json` (segmentos com palavras `{i, f, p}`),
  `transcricao_para_claude.txt`, `legenda_video_completo.srt`, `cortes.json` (versão 3; `cortes_anterior.json`,
  `cortes.bak.json`), `prontos\` (`NN - título.mp4`, `publicacao.json`, `textos_para_postar.txt`, `antigos\`,
  `_gerando_NN.mp4` temporário), `legendas\NN_original.json` / `NN_editada.json` (com o trecho; as de outro trecho
  vão para `legendas\antigas`), `edicao_shorts\NN_sugestao.json` / `NN_edicao.json`, `falantes.json` (voz → pessoa
  por Short, com o trecho), `retranscricao_cache.json`, `falantes_cache.json`, `edicao.json` (vídeo longo,
  versão 2), `episodio\` (episódio, `episodio.json`, `textos_episodio.txt`, `_temp\`), `miniatura.png`.
- Todo JSON é gravado com `gravar_json` (arquivo `.gravando` + troca: nunca fica pela metade). Nada de mídia é
  apagado de vez: vai para a Lixeira (`nucleo/limpeza.py`, que tenta de novo se o Windows estiver segurando o arquivo).

## Como as partes conversam
- **A tela** (`app/interface/`) roda os passos pesados como **processos separados**: `rodar_script("modulo", ...)`
  (com o Studio aberto: escondido, saída na tela Tarefa; sem ele: janela preta) (`python -m nucleo.transcrever`, `shorts.gerar_shorts`, `videos_longos.editar_episodio`...).
  Cada script usa `comum.rodar(main)` (erro → registro + código de saída 1; `--pausar` espera o ENTER).
- **Trabalho curto na própria tela** vai em segundo plano com `utilidades.em_segundo_plano` (o Tkinter só aceita
  mexer na tela pela linha principal). Nunca rodar ffmpeg/cópia de vídeo direto num botão.
- **Nada de janela solta (desde a 1.9.2)**: toda "janela" é criada com `telas.nova_janela(pai)` (no lugar de
  `tk.Toplevel`) e vira uma `TelaInterna` dentro da janela principal (barra "← Voltar", "Abertas agora" na lateral;
  `Navegacao` em `studio.navegacao`). Ela aceita os comandos de janela (title, geometry < 1000 de largura = tela
  pequena centralizada, protocol, lift, deiconify...) e copia a etiqueta (bindtags) para os widgets de dentro, para os
  atalhos de `self.jan.bind` funcionarem. Eventos `<<TelaMostrada>>` / `<<TelaEscondida>>`. `rodar_script(...)` com
  o Studio aberto roda ESCONDIDO e mostra a saída na tela Tarefa (`interface/tela_tarefa.py`; lê `xx%`, `[n/total]`,
  responde `input()`). Sem o Studio (testes, scripts sozinhos) `nova_janela` devolve um `tk.Toplevel`. Nos testes:
  `telas.janelas(st)` lista as abertas.
- **Janelas que abrem uma vez só**: `utilidades.janela_ja_aberta(chave)` / `lembrar_janela(chave, obj)` (publicar,
  revisão do vídeo longo, Claude por projeto, Excluir); o editor de legendas usa `EditorLegendas.abrir()`.
- **Atualização** (`nucleo/atualizacao.py`): ao abrir (instalado: Release; dev: `sincronizar_antes_de_abrir`) e, desde
  a 1.11.5, de hora em hora com o Studio aberto (`Studio.procurar_atualizacao_de_hora_em_hora`, `sozinho=True`: aviso
  no canto uma vez + botão `btn_atualizacao` na barra da esquerda, sem abrir tela). O "Atualizar agora" pergunta se
  tem tarefa rodando (`_pode_atualizar_agora`) e fecha com `fechar(perguntar=False)`.
- **Menus de botão direito**: `interface/menus.py` (todo menu ganha "🐞 Reportar bug" no fim). Cores e estilos:
  `interface/tema.py`. Avisos no canto: `notificacao.notificar`.
- A lista de projetos é recalculada a cada 4 s (`Studio.auto_atualizar` → `nucleo/projetos.listar_projetos`) e só
  redesenha quando a "assinatura" muda.
- `subprocess` chamado a partir da tela (pythonw) precisa de `creationflags=CREATE_NO_WINDOW`, senão pisca uma
  janela preta (`nucleo/video.SEM_JANELA`).

## Design (1.13.0)
- **Tema único** (`interface/tema.py`): toda cor e fonte vem de lá (teste em `testes/test_1_13_0.py` procura cor/fonte
  solta); letra mínima 9; contraste ≥ 4,5:1 (`PARES_DE_CONTRASTE`); emoji só em menu via `tema.com_icone(acao, texto)`.
- **Trilha de etapas** (`interface/trilha.py`) nas abas Shorts e Vídeos longos; as etapas e os números do cartão vêm de
  `nucleo/etapas.py` (cache por data+tamanho do arquivo; `info["etapas"]`, `info["numeros"]`, `info["numeros_longo"]`).
- **Andamento das tarefas** (`nucleo/progresso.py`): lê "[k/n] etapa xx%" e "falta ~HH:MM:SS" da saída; usado pela tela
  Tarefa (frase grande, %, tempo que falta, "Ver detalhes", botões do que fazer depois em `acoes_depois`) e pelo
  "Rodando agora" do Início. Início = Continuar (`Studio.itens_para_continuar`), Rodando agora, próximos 7 dias.
- **Avisos**: `notificacao.HISTORICO` (últimos 30, só na memória) + sino na barra lateral (`interface/janela_avisos.py`).

## Shorts (detalhes)
- `shorts/gerar_shorts.py`: mede o corte, prepara a legenda (`legendas.py`: retranscrição com Whisper mais preciso
  só com placa NVIDIA, conferida com a original; alinha o texto do Claude no tempo das palavras), vozes
  (`falantes.py`, sherpa-onnx), música e efeitos (`audio_short.py`, `biblioteca.py`, edição em `edicao.py`),
  censura (`censura.py`) e monta o ffmpeg (`montagem.py`: abertura + corte + final borrado com INSCREVA-SE, ducking).
  Enquanto um ffmpeg roda, a legenda do próximo já é preparada (um render por vez).
- **Tamanho (1.11.5)**: o Short PRONTO (gancho + corte + final) tem no máximo `shorts_duracao_maxima` (60 s); o
  pedido e o `validador` usam `shorts/duracao.py`; passou = `medir_corte` põe `velocidade` (até
  `shorts_velocidade_maxima`, 1.25) e `montagem` acelera tudo no fim (`setpts` + `atempo`). `m["total"]` = antes de
  acelerar (legenda/música usam), `m["total_final"]` = o arquivo.
- `--so N` renderiza só o Short N (editor). O número do Short = posição do corte no `cortes.json`.
- **Lote** (`shorts/lote.py`, telas `janela_preparar_lote.py` e `janela_lote.py`): vários vídeos; duas linhas ao
  mesmo tempo (linha 1: transcrever + Claude; linha 2: gerar Shorts), processos escondidos, estado em `lote.json`
  (retoma se o app fechar). O progresso vem lendo a saída (`[n/total]`, `xx%`).

## Claude no PC
- **Sem janela** (`nucleo/claude_local.py`): `claude -p --output-format json --tools "" --no-session-persistence`,
  pedido pela entrada do programa; tenta 3 vezes; JSON errado = pede de novo uma vez; live longa = partes
  (`dividir_transcricao`) pedidas ao mesmo tempo (`pedir_partes`, 2 por padrão). Usado por
  `shorts/cortes_com_claude.py` e `videos_longos/edicao_com_claude.py`; tela de progresso `janela_claude.py`.
- **Publicar** (`publicacao/`): `rascunhos.py` (título, descrição, horário) → revisão `janela_publicar.py` →
  `fila.py` (status na fila/enviando/agendado/publicado/erro) → `pacote.py` (pasta em `publicar\` com o vídeo
  LIGADO por hard link ou copiado, thumb, `dados.txt`) → `claude_pc.py` (abre o Claude Code com `--chrome`, ou
  copia o pedido para o Cowork). O Claude grava `resultado.json` no pacote; a tela Publicação confere a cada 4 s.
  `publicar\` = só `ENVIAR ESTES VIDEOS` (`pacote.pasta_enviar`, os vídeos do envio ligados, você arrasta todos; até a
  1.11.2 era `_para_enviar`) e `pacotes\` (`pasta_pacotes`: um pacote por vídeo + `pedido_*.txt`). O Claude Code abre a
  pasta de enviar com `explorer.exe` (liberado por `--allowedTools "Bash(explorer.exe:*)"`, antes do `--add-dir`).
  Horários sempre de Brasília (`horario.py`): Shorts às 12:00, um por dia.

## Vídeo longo
- **Aba Vídeos longos = 4 passos** (Juntar, Transcrever, Editar, Publicar). Juntar (1.13.0) = tela interna
  `interface/janela_juntar.py` + processo `python -m videos_longos.juntar <final.mp4> <partes...> [--transcrever]`
  (o `juntar_videos_gui.ps1` ficou sem botão na 1.13.0 e sai na versão seguinte). A "Edição do Claude" ficou só no botão
  direito: o título/descrição/tags o Publicar pede ao Claude se faltarem (`_pedir_textos_do_episodio`). O `edicao.json`
  existir NÃO quer dizer que o Claude editou (o Auto-Edit também cria): usar `pedido_edicao.tem_edicao_do_claude`.
- `videos_longos/pedido_edicao.py` (pedido, formato e normalização do `edicao.json`, plano de trechos),
  `editar_episodio.py` (cada trecho recodificado com corte exato, 2 trechos ao mesmo tempo, depois junta sem
  recodificar; outro no fim com `outro.py`), revisão `interface/janela_edicao.py`.
- **Cortes de pausa automáticos** (`videos_longos/pausas.py`, desde a 1.8.0): além dos trechos grandes do Claude,
  `montar_plano` tira as pausas sem fala (> 4 s), deixando 3 s antes de voltar a falar, 1 s depois, os picos de
  som do jogo (`atividade.json`, medido no "Gerar") e o que o Claude marcou em `manter` no `edicao.json`.
  `plano["secas"]` = emendas de pausa (corte seco, sem fade de vídeo). `"cortar_pausas": false` no `edicao.json`
  desliga só naquele vídeo.

## Auto-Edit e editor de vídeo (desde a 1.9.0)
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
  Desempenho (1.11.1): `trechos.resolver` / `_sem_sobrepor` = varredura em ordem; `MapaTempo` usa bissecao;
  `decidir_cortes._sem_cortar_palavra` / `_tem_palavra` = bissecao nas palavras. Nada de laço "cada X contra todos"
  nessas contas (live de 9 h = ~80 mil palavras e milhares de sugestões). `testes/test_desempenho.py` compara com o
  jeito antigo e mede o tempo. `versoes.todas()` recebe os sinais/palavras que o editor já leu.
- `edicao.json` versão 3: o do Claude (`remover`, `manter`, `capitulos`...) + `trechos` (acao manter/cortar/acelerar,
  origem auto/manual, revisado), `marcadores`, `introducao`, `serie`, `predefinicao`. `trechos.resolver()`: manual ou
  revisado vence a sugestão; introdução e `manter` do Claude protegidos (só corte manual com `forcar`). Com
  `trechos` (só a `predefinicao` não basta, desde a 1.10.0), `montar_plano` usa os trechos e DESLIGA o corte de pausas da 1.8.0 (`pausas.py`).
  `plano["velocidades"]` = trechos acelerados (setpts + atempo em `render_parte`). O episódio continua de onde parou
  (`_temp\episodio\plano.json` + `feitas.json`). Desde a 1.10.0, `partes_do_plano` divide trechos
  longos em pedaços (`dividir_em_pedacos`, `episodio_pedaco_max_s` = 300 s) que emendam sem fade (`continua_ini` /
  `continua_fim`; partes = tuplas de 7 campos, `_parte()` completa as antigas). Ao abrir, o Studio pergunta se quer
  continuar um episódio pela metade (`videos_longos/retomar.py`); ao fechar com tarefa rodando, pergunta e para tudo
  (`tela_tarefa.rodando()`, `parar()` usa `taskkill /T` no Windows).
- `app/editor/`: `janela_editor.py` (mesma janela para longo e Short; com `container=` fica ENCAIXADO e compacto: desde a
  1.9.1 o Short é editado dentro de `interface/editor_legendas.py`, coluna da direita, `abrir_video()`), `estado.py` (cérebro testável sem tela),
  `timeline.py` (Canvas), `player.py` (mpv embutido via `wid`; Linux usa `vo=x11`; sem `libmpv-2.dll` =
  `PlayerMiniaturas`; `FAMOSOZORA_SEM_MPV=1` nos testes), `arquivos.py`. Short: `edicao_shorts\NN_autoedit.json`
  (limites + trechos); `gerar_shorts.medir_corte(..., pasta)` lê os `internos`, `montagem` corta com trim+concat e a
  legenda passa pelo `MapaTempo`. No Linux, fechar o editor destrói a janela ANTES de terminar o mpv (senão X BadWindow).
- Build: `montar_app.ps1` copia `autoedit` e `editor` e baixa o `libmpv-2.dll` (shinchiro, `mpv-dev-x86_64-*.7z`);
  se falhar, só avisa.

## Reels e TikTok (1.12.0)
- Aba `interface/pagina_redes_sociais.py` (+ tela "Contas do robô") e pasta `app/redes_sociais/`. Ganchos no resto do
  código marcados `# redes sociais (1.12.0)` (janela_principal, tela_tarefa, comum, requirements, montar_app, test_telas).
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

## Testes
- `python -m pytest` = rápidos; `python -m pytest -m lento` = de ponta a ponta (ffmpeg de verdade) e telas botão a
  botão (`testes/test_telas.py`, `testes/test_editor_telas.py`, precisa de tkinter; no Linux, rodar com `xvfb-run`).
  Alguns só rodam no Windows. Vídeo de amostra do Auto-Edit: `testes/amostra_autoedit.py`.
- `testes/conftest.py` troca `%LOCALAPPDATA%` e a pasta de trabalho por pastas temporárias (nunca mexe nos dados reais).
- Os testes de tela trocam `subprocess`, `rodar_script`, `abrir` etc. por funções que só anotam no `registro`.
  O que roda em segundo plano: esperar com `_esperar(st, condição)`.
- Conferir o código: `python -m ruff check app testes` (formatação: black, linha de 120).

## Lançar uma versão
1. Revisar os bugs reportados (regra lá em cima). 2. Aumentar `app/versao.py`. 3. Escrever a seção no
`CHANGELOG.md` (o texto vira as notas do Release). 4. Commit + push na `main`: o GitHub Actions
(`.github/workflows/build.yml`) roda os testes rápidos e o ruff numa máquina separada (job `testes`; se falhar, a
versão não sai) e depois monta o instalador (`build/montar_app.ps1` + `build/instalador.iss`) e publica o
Release, só se a versão ainda não tiver Release. Em pull request para a `main`, só roda os testes. Os testes
precisam passar no Windows (a máquina do GitHub é Windows). Mudou a versão sem querer lançar? Não faça push na `main`.
O instalador copia o Python inteiro da máquina de build: nunca instalar ferramentas de teste nesse job.

## Armadilhas conhecidas
- Windows segura arquivos abertos (player, Explorer fazendo miniatura, antivírus): mandar para a Lixeira pode
  falhar na primeira tentativa (`limpeza.mandar_para_lixeira` já tenta de novo).
- Pacotes de publicação usam hard link: excluir o Short em `prontos\` não libera o espaço enquanto o pacote em
  `publicar\` existir. Por isso o Studio manda para a Lixeira o pacote de vídeo no ar há 7 dias (ao abrir;
  `publicar_limpar_pacotes_dias`) e o Excluir leva os pacotes já publicados do projeto (`publicacao/pacote.py`).
  Tamanhos: `limpeza.tamanho_dos_itens` conta cada arquivo ligado uma vez só.
- Placa NVIDIA: Whisper na placa (float16) e NVENC; sem placa, tudo cai para o processador. A transcrição e a
  geração de Shorts do lote podem usar a placa ao mesmo tempo.
- Nomes de projeto vêm de `nome_seguro(nome do vídeo)`: dois vídeos com o mesmo nome caem no mesmo projeto
  (o transcrever avisa).
