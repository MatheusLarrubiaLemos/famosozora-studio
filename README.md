# FamosoZora Studio

App para Windows que transforma as lives do canal [FamosoZora](https://www.youtube.com/@famosozora) em Shorts e em episódios editados, e publica no YouTube. O fluxo:

1. Transcreve o vídeo com o Whisper.
2. O Claude (o Claude Code do seu PC) escolhe os cortes e edita o vídeo longo com um clique, seguindo as [diretrizes do canal](docs/DIRETRIZES%20DO%20CANAL.md).
3. O app gera os Shorts (gancho, legenda colorida por pessoa, música, efeitos e final "Inscreva-se") e o episódio (sem gancho, com transições suaves e o outro no final).
4. Você revisa e o Claude agenda no YouTube Studio pelo seu Chrome ([docs/PUBLICAR.md](docs/PUBLICAR.md)).

## Instalar (qualquer PC com Windows 10/11)

1. Abra **[Releases](../../releases/latest)** e baixe o `FamosoZora-Studio-Setup-X.Y.Z.exe`.
2. Abra o arquivo. Se aparecer "O Windows protegeu o computador", clique em **Mais informações → Executar assim mesmo**.
3. Pronto: abra o **FamosoZora Studio** pelo atalho da Área de Trabalho.

Não precisa instalar Python, ffmpeg nem nada mais. Com placa NVIDIA, o app oferece ativar a aceleração; sem ela, tudo funciona no processador.

**Atualizar:** baixe o instalador da versão nova e instale por cima. Seus vídeos e Shorts não são apagados.

## Novidades

Veja o [CHANGELOG.md](CHANGELOG.md) (patch notes, com o número da versão e todas as mudanças).

## Para quem mexe no código

### Mapa do projeto

```
app/
├─ main.py              abre o programa
├─ versao.py            número da versão
├─ interface/           tudo que é tela
├─ shorts/              como os Shorts são montados
├─ videos_longos/       episódio editado e juntar vídeos
├─ autoedit/            Auto-Edit: analisa a live e sugere os cortes (som, imagem, Claude, regras)
├─ editor/              editor de vídeo do Studio (player mpv, timeline, Ajustar corte do Short)
├─ nucleo/              base usada por todo mundo (pastas, ffmpeg, Whisper, transcrição, Claude sem janela)
├─ publicacao/          publicar no YouTube: fila, horário, pacote e o pedido ao Claude
├─ canal/               o canal ligado: login do Google, números, retenção em cima dos cortes, o que fazer hoje
├─ automatico/          edita sozinho o que cai na pasta das gravações: vigia, fila, decisões e diário (nunca posta)
├─ aprendizado/         estuda vídeos de referência, guarda só números, usa na edição e testa no canal
├─ redes_sociais/       aba Reels e TikTok: o robô que posta o Short no TikTok e no Instagram (1.12.0)
├─ qualidade/           mede um vídeo pronto, compara a versão anterior com a nova (teste cego) e guarda o kit ouro (1.21.0)
└─ padrao/              configurações do canal (config.json, pessoas.json, vocabulario.txt, correcoes.txt, censura.txt)
musicas/                músicas de fundo dos Shorts, uma subpasta por clima (engracado, epico... e geral)
efeitos/                efeitos sonoros dos Shorts, uma subpasta por categoria (risada, impacto...)
docs/                   guias (COMO USAR.md, PUBLICAR.md, REDES SOCIAIS.md) e DIRETRIZES DO CANAL.md
└─ relatorios/          relatórios antigos de diagnóstico e de testes de cada versão (só no GitHub)
build/                  monta o instalador (montar_app.ps1 + instalador.iss)
CHANGELOG.md            patch notes de cada versão
testes/                 testes automáticos (pytest)
```

### Quero mudar X → abra o arquivo Y

| Quero mudar... | Abra |
|---|---|
| As cores, as fontes e os estilos de TODAS as telas | `app/interface/tema.py` |
| O balão de informação (o tempo de espera, o visual) | `app/interface/dica.py` |
| A animação dos painéis que abrem e fecham (menu da esquerda, lista de lives do editor) | `app/interface/animacao.py` |
| As regras dos cortes automáticos (silêncio, sem jogo, sem ação, margens, ímã) | `app/autoedit/decidir_cortes.py` (a conta) e `app/autoedit/predefinicoes.py` (os números) |
| Onde o Studio acha risada, grito, susto e silêncio no som da live | `app/autoedit/eventos.py` |
| O que as suas marcas da live e o chat fazem na escolha dos momentos | `app/autoedit/pistas.py` (e `marcador.py`, `chat_da_live.py`) |
| O banco com os momentos de todas as lives | `app/autoedit/banco_momentos.py` |
| Quais pedaços das lives do ano são transcritos | `app/videos_longos/triagem.py` |
| As etapas do "Analisar a live" (proxy, som, imagem, miniaturas, Claude) | `app/autoedit/analisar.py` (e um arquivo por etapa na mesma pasta) |
| O que o Claude vê nas telas e na conversa (Auto-Edit) | `app/autoedit/classificar_cenas.py` e `app/autoedit/classificar_fala.py` |
| Cortes que se sobrepõem, tempo original → final, desfazer | `app/autoedit/trechos.py` |
| A janela do editor de vídeo (botões, atalhos, modos de reprodução) | `app/editor/janela_editor.py` |
| A timeline do editor (faixas, cores, zoom, arrastar bordas) | `app/editor/timeline.py` |
| O player do editor (mpv; sem ele, miniaturas) | `app/editor/player.py` |
| O que o editor lê e grava (edicao.json, NN_autoedit.json, "Criar Short daqui") | `app/editor/arquivos.py` |
| A barra lateral, tela cheia, arrastar e soltar | `app/interface/janela_principal.py` |
| Telas que abrem dentro do Studio (Voltar, "Abertas agora") | `app/interface/telas.py` |
| A tela Tarefa (andamento de transcrever/renderizar, sem janela preta) | `app/interface/tela_tarefa.py` |
| A tela Início (pendências) | `app/interface/pagina_inicio.py` |
| A tela Início da interface nova (próximo passo, Ctrl+K) | `app/interface_web/inicio.py` e `app/interface_web/web/app.js` |
| As telas da interface nova (Shorts, Vídeos longos, Publicação, Reels e TikTok, Configurações) | `app/interface_web/web/telas.js` (tela) e `app/interface_web/paginas.py` / `dados.py` (motor) |
| As janelas da interface nova (revisar Shorts, publicar, juntar, excluir, espaço, retrospectiva antiga) | `app/interface_web/web/janelas.js` (tela), `legendas.py`, `paginas.py`, `extras.py` (motor) |
| A retrospectiva do ano (criar; a revisão é a da série) | `app/interface_web/web/retrospectiva.js` (tela), `app/interface_web/retrospectiva.py`, `app/videos_longos/retrospectiva.py` (as lives), `app/videos_longos/roteiro_retrospectiva.py` (o roteiro) |
| O que um botão da interface nova faz | `app/interface_web/acoes.py` (`executar`) |
| Cores e formato das telas novas | `app/interface_web/web/estilo.css` e `telas.css` |
| Se o Studio abre na interface nova ou na de antes | `app/main.py` |
| A tela Configurações | `app/interface/pagina_configuracoes.py` |
| A tela Publicação (a fila) | `app/interface/pagina_publicacao.py` |
| A aba Reels e TikTok (lista, botão Postar, botão direito, tela ⚙ Contas) | `app/interface/pagina_redes_sociais.py` |
| Quais Shorts aparecem na aba Reels e TikTok e quando liberam | `app/redes_sociais/lista.py` |
| O texto que vai no TikTok e no Reels (limites, hashtags) | `app/redes_sociais/legenda.py` |
| Os botões e campos que o robô procura nos sites (o TikTok/Instagram mudou o site) | `app/redes_sociais/seletores.py` |
| Os passos do robô no TikTok / no Instagram | `app/redes_sociais/tiktok.py` / `app/redes_sociais/instagram.py` |
| O navegador do robô (perfil, prints de erro, legenda lida de volta) | `app/redes_sociais/navegador.py` |
| O que foi postado onde e as regras de nunca postar duas vezes | `app/redes_sociais/estado.py` e `app/redes_sociais/postar.py` |
| Os menus de botão direito (o jeito de montar) | `app/interface/menus.py` |
| As notificações do canto da tela | `app/interface/notificacao.py` |
| Os botões, as colunas e o botão direito da tela Shorts | `app/interface/aba_shorts.py` |
| Os botões, as colunas e o botão direito da tela Vídeos longos | `app/interface/aba_videos_longos.py` |
| Os cartões de projeto e o botão claro do próximo passo (igual nas duas telas) | `app/interface/aba_base.py` |
| Selecionar vários vídeos (caixinha, Ctrl, Shift, "Selecionar todos") | `app/nucleo/selecao.py` (a regra) e `app/interface/aba_base.py` (a lista) |
| Gerar os Shorts de vários vídeos de uma vez (o lote: etapas, `lote.json`, pausar, cancelar, retomar) | `app/shorts/lote.py` |
| A janela Preparar lote (ordem, Pular / Gerar de novo, avisos) | `app/interface/janela_preparar_lote.py` |
| A tela do lote e o resumo do fim | `app/interface/janela_lote.py` |
| A janela Excluir (as 3 opções) | `app/interface/janela_excluir.py` |
| A janela do aviso de atualização | `app/interface/aviso_atualizacao.py` |
| O "🐞 Reportar bug" (botão direito em qualquer tela): a janela e o que vai junto no relato | `app/interface/reportar_bug.py` (a janela) e `app/nucleo/relato_bug.py` (monta o relato sem dados pessoais) |
| Janelas que abrem uma vez só (clicar de novo traz a aberta para a frente) | `app/interface/utilidades.py` (`janela_ja_aberta` e `lembrar_janela`) |
| Como o app procura versão nova (GitHub e git) | `app/nucleo/atualizacao.py` |
| O que cada opção de Excluir manda para a Lixeira | `app/nucleo/limpeza.py` |
| O limite de espaço, a conta de cada projeto e o que sugerir mandar para a Lixeira | `app/nucleo/espaco.py` |
| A tela "Liberar espaço" | `app/interface/janela_espaco.py` |
| As miniaturas dos cartões | `app/nucleo/miniatura.py` |
| O editor de legendas (tela de revisão) | `app/interface/editor_legendas.py` |
| Como a legenda editada é guardada e dividida em linhas | `app/shorts/revisao.py` |
| A censura (máscara `p***`, lista, bip) | `app/shorts/censura.py` |
| O corretor ortográfico | `app/nucleo/ortografia.py` |
| A janela de revisão antes de publicar | `app/interface/janela_publicar.py` |
| A fila de publicação (situações, retomada) | `app/publicacao/fila.py` |
| O horário automático (12:00 de Brasília, um por dia) | `app/publicacao/horario.py` |
| Quantos Shorts seguidos do mesmo jogo, e a conta do estoque | `app/publicacao/ordem_shorts.py` |
| Os sons que o Studio cria (receitas) e a anotação de origem | `app/nucleo/pacote_sons.py` |
| O pacote de postagem e o pedido ao Claude | `app/publicacao/pacote.py` |
| O "Vídeo relacionado" dos Shorts (para onde cada um leva, os que faltam, o pedido) | `app/publicacao/relacionado.py` |
| Como o Studio acha e chama o Claude Code / Cowork | `app/publicacao/claude_pc.py` |
| O que o Claude (Cowork) pode pedir ao Studio por arquivo (pasta `automacao`) | `app/interface_web/automacao.py` e o manual `docs/AUTOMACAO.md` |
| Título, descrição e horário que aparecem na revisão | `app/publicacao/rascunhos.py` |
| As 5 opções de título, o resumo e as 3 thumbs | `app/publicacao/embalagem.py` (pedido e conferência), `thumbs.py` (desenho) |
| Os avisos de português, palavrão e título repetido | `app/publicacao/revisor.py` |
| O pacote da live / a tela final e o teste de thumbs | `app/publicacao/pacote_live.py` / `acabamento.py` |
| Arrumar as descrições dos vídeos antigos | `app/canal/corrigir.py` |
| Pedir ao Claude sem janela (tentativas, partes ao mesmo tempo, JSON) | `app/nucleo/claude_local.py` e a janela `app/interface/janela_claude.py` |
| Gerar cortes com o Claude (juntar partes, salvar) | `app/shorts/cortes_com_claude.py` |
| Editar o vídeo longo com o Claude | `app/videos_longos/edicao_com_claude.py` |
| O outro no final do vídeo longo | `app/videos_longos/outro.py` |
| A janela de revisão do vídeo longo | `app/interface/janela_edicao.py` |
| A tela de marcar câmera e gameplay | `app/interface/marcar_camera.py` |
| Cores das telas, abrir pastas e arquivos | `app/interface/utilidades.py` |
| O visual da legenda (tamanho, cor, palavra em destaque) | `app/shorts/legendas.py` |
| O tamanho máximo do Short (1 minuto) e a aceleração para caber | `app/shorts/duracao.py` |
| Como cada Short é montado: gancho, texto do começo, enquadramento, efeitos e final | `app/shorts/plano_visual.py` |
| Abertura, final "INSCREVA-SE", mixagem (música, ducking, efeitos) e qualidade do Short | `app/shorts/montagem.py` |
| Os textos para postar (YouTube) | `app/shorts/textos.py` |
| A ordem em que o Short é gerado | `app/shorts/gerar_shorts.py` |
| Quem fala em cada parte do corte (detector de vozes) | `app/shorts/falantes.py` |
| O cadastro de pessoas, as cores e a regra "sem dono = FamosoZora" | `app/shorts/pessoas.py` |
| O painel Falantes e a janela Pessoas e cores | `app/interface/painel_falantes.py` e `app/interface/janela_pessoas.py` |
| A aba Áudio e edição do editor (música e efeitos de um Short) | `app/interface/painel_audio.py` |
| Como os Shorts são escolhidos (os passos, a nota de 0 a 100, os vetos, o juiz) | `app/shorts/escolha.py` (os passos), `avaliar.py`, `juiz.py` e `texto_final.py` |
| A janela com todos os trechos avaliados e o botão de trocar um Short | `app/interface_web/escolha.py` e `web/escolha.js` |
| O pedido de cortes de copiar e colar (sem o Claude Code no PC) | `app/shorts/pedido_cortes.py` |
| O formato do `cortes.json` (versão, migração, teto de Shorts) | `app/shorts/cortes.py` |
| As pastas de músicas e efeitos e a escolha da música por clima | `app/shorts/biblioteca.py` |
| A sugestão de música e efeitos de cada Short e a prévia de áudio | `app/shorts/audio_short.py` |
| Onde fica a edição de cada Short (`edicao_shorts\NN_edicao.json`) | `app/shorts/edicao.py` |
| O pedido de edição do vídeo longo e as regras do `edicao.json` | `app/videos_longos/pedido_edicao.py` |
| Como o episódio é renderizado (emendas, outro, prévia, capítulos) | `app/videos_longos/editar_episodio.py` |
| Os cortes automáticos das pausas sem fala do vídeo longo (contexto, ação do jogo) | `app/videos_longos/pausas.py` |
| A tela de juntar vídeos (partes da live) | `app/interface/janela_juntar.py` (tela) e `app/videos_longos/juntar.py` (o ffmpeg) |
| A transcrição (Whisper) | `app/nucleo/transcrever.py` e `app/nucleo/whisper.py` |
| Onde ficam as pastas e os valores padrão do `config.json` | `app/nucleo/comum.py` |
| Comandos do ffmpeg e o teste da placa NVIDIA | `app/nucleo/video.py` |
| Em que passo cada projeto está (lista da janela) | `app/nucleo/projetos.py` |
| O vocabulário, as correções e a marcação de câmera do canal | `app/padrao/` |
| O que vai no instalador | `build/montar_app.ps1` e `build/instalador.iss` |
| A tela Canal (lista de hoje, vídeos, gráfico de retenção, janela de ligar) | `app/interface_web/web/canal.js` e `canal.css` (tela), `app/interface_web/canal.py` (motor) |
| O que a edição automática decide sozinha (tempos, papo, dividir, título e thumb) | `app/automatico/decisoes.py` |
| A ordem dos passos, as tentativas e as esperas da edição automática | `app/automatico/motor.py` (a fila) e `passos.py` (o que cada passo roda) |
| O que o corretor acha e como conserta cada problema | `app/automatico/problemas.py` (contas) e `corretor.py` (arquivos) |
| Onde cada técnica aprendida entra na edição, e com que frase | `app/aprendizado/aplicar.py` |
| Quando uma técnica em teste é aprovada ou desfeita | `app/aprendizado/testes_no_canal.py` |
| O que dá para aprender com um vídeo de referência, e até onde | `app/aprendizado/tecnicas.py` (faixas) e `conhecimento.py` (quando vale) |
| Quando uma gravação está pronta e quais são partes da mesma live | `app/automatico/vigia.py` e `partes.py` |
| A tela Prontos para postar | `app/interface_web/web/prontos.js` e `prontos.css` (tela), `app/interface_web/prontos.py` (motor) |
| O login do Google e onde a autorização fica guardada | `app/canal/login.py` e `cofre.py` (guia para o dono: `docs/LIGAR O CANAL.html`) |
| Os números do YouTube (o que buscar, quando, por quanto tempo guardar) | `app/canal/videos.py`, `numeros.py`, `alcance.py`, `coletar.py`, `guarda.py` |
| Achar onde o público saiu, pulou ou voltou, e o que passava ali | `app/canal/retencao.py` e `partes.py` |
| Comparar com a mediana / o que fazer hoje | `app/canal/comparar.py` / `app/canal/hoje.py` |
| Medir um vídeo pronto (volume, tela preta, congelado, clarões) e os limites | `app/qualidade/medidas.py` |
| Comparar a versão anterior com a nova (teste cego, lado a lado) | `app/qualidade/comparar.py`, `lado.py` e `resultado.html` |
| O kit ouro (Shorts marcados como bons e ruins) e a conta de quanto uma nota separa os dois | `app/qualidade/kit_ouro.py` |
| O que o `.bat` de desenvolvedor prepara | `build/preparar_dev.ps1` |

### Onde ficam as configurações

- **Na pasta do GitHub (modo desenvolvedor):** em `app/padrao/`, `musicas/` e `efeitos/`. O que você mudar ali (vocabulário, correções, pessoas e cores, marcação de câmera, música ou efeito novo) vai para o GitHub no **Commit + Push** e chega aos outros PCs.
- **No app instalado:** as do GitHub vêm dentro do app. O que for mudado pelo app fica só naquele PC, em `%LOCALAPPDATA%\FamosoZora Studio\configuracoes`, `\musicas` e `\efeitos`, e vale junto com as do GitHub.
- **A pasta de trabalho é descartável:** tem só vídeos e projetos em produção. Depois de publicar, pode excluir o que pesa (botão direito → Excluir).

### Configurar em outro PC (por exemplo, o notebook)

O GitHub é a versão oficial do código. Cada PC tem uma cópia, e o GitHub Desktop leva as mudanças de um para o outro.

1. **Instale o GitHub Desktop:** baixe em [desktop.github.com](https://desktop.github.com), instale e entre com a sua conta do GitHub.
2. **Instale o Python 3.12:** baixe em [python.org](https://www.python.org/downloads/release/python-31210/) o "Windows installer (64-bit)". Na primeira tela do instalador, **marque "Add python.exe to PATH"** e clique em "Install Now".
3. **Clone o repositório:** no GitHub Desktop, *File → Clone repository*, escolha `famosozora-studio` e uma pasta (por exemplo, `C:\FamosoZora\famosozora-studio`). Clique em *Clone*.
4. **Abra o `Studio (modo desenvolvedor).bat`** dessa pasta, com dois cliques. Na primeira vez ele prepara tudo sozinho (leva alguns minutos e precisa de internet):
   - cria a pasta `.venv` e instala as bibliotecas;
   - baixa o ffmpeg para a pasta `bin`;
   - se o PC tiver placa NVIDIA, baixa as bibliotecas dela. Sem placa, tudo funciona no processador, só mais devagar.
5. Na primeira abertura, o Studio pergunta qual vai ser a **pasta de trabalho** deste PC. Ela pode ser diferente em cada PC.

Nas próximas vezes, o `.bat` só confere o que mudou e abre em poucos segundos.

**Regra de ouro (para não dar conflito entre os PCs):**
- **Antes de mexer:** no GitHub Desktop, *Fetch origin* e depois *Pull origin*. O Studio também confere sozinho ao abrir e pergunta se quer baixar o código novo.
- **Depois de mexer:** *Commit* e depois *Push origin*. O Studio avisa ao abrir se ficou alguma coisa sem enviar.

### Dia a dia

- **Testar sem instalar:** abra o `Studio (modo desenvolvedor).bat`. Ele prepara o que faltar e abre o Studio.
- **Reinstalar as bibliotecas:** rode o `.bat` com a palavra `instalar` (ou *Configurações → Atualizar dependências*).
- **Rodar os testes:** `.venv\Scripts\python -m pytest` (rápidos) e `.venv\Scripts\python -m pytest -m lento` (vídeo de amostra do começo ao fim e botão a botão). Os relatórios de testes de cada versão estão em `docs/relatorios/`.
- **Formatar e conferir o código:** `python -m black app` e `python -m ruff check app` (configurados no `pyproject.toml`; instale com `pip install -r requirements-dev.txt`).
- **Lançar uma versão:**
  1. Aumente o número em `app/versao.py`.
  2. Escreva a seção da versão no `CHANGELOG.md`.
  3. Faça **Commit** e **Push**.
- O GitHub Actions (`.github/workflows/build.yml`) roda os testes e, se todos passarem, monta o instalador e publica o Release sozinho. Se algum teste falhar, a versão não sai (veja o erro na aba *Actions*).
- Vídeos e Shorts **nunca** ficam aqui: eles ficam na pasta de trabalho, que é escolhida no Studio.
