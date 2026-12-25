<!-- Plano da troca da interface do Studio (Tkinter -> tela em HTML com pywebview): a decisao, como vai funcionar
     e as etapas, uma por versao. Atualize a lista de etapas quando uma ficar pronta. -->
# Interface nova (plano, terminado na 1.30.0)

> Este texto é a história da troca. Como as telas funcionam hoje: `docs/ARQUITETURA.md`, seção "Interface".

## A decisão
A interface do Studio vai trocar do **Tkinter** para **telas em HTML** abertas pelo **pywebview** (decidido na 1.17.0,
depois dos protótipos em Electron, Tauri e pywebview: os três mostram a mesma tela, então a escolha foi pela moldura).

Por que o pywebview:
- **Tudo continua em Python.** O motor (Whisper, ffmpeg, Claude, Auto-Edit, publicação) não muda; o instalador, o
  Python portátil e a atualização continuam os mesmos. O Tauri pediria Rust, e o Electron, Node.js.
- **Leve.** Usa o Edge WebView2, que já vem no Windows 10 e 11. O Electron somaria uns 250 MB ao instalador.
- **Visual moderno.** Mesma tela do Electron e do Tauri: cantos arredondados, animações, linha do tempo fluida
  (desenhada pela placa de vídeo) e o player do próprio navegador.

## Como vai funcionar
- Um **servidor só deste PC** (`127.0.0.1`, porta livre escolhida na hora) entrega as telas (HTML, CSS, JavaScript)
  e os dados: `app/interface_web/servidor.py`. As telas ficam em `app/interface_web/web/` e a janela em
  `app/interface_web/janela.py` (`python -m interface_web.janela <projeto>`).
- A janela do pywebview roda como **processo separado** (regra do Studio: nada pesado dentro da tela). Assim, durante a
  troca, o Studio de hoje (Tkinter) abre as telas novas como janelas à parte, e as duas convivem.
- O player toca a **cópia leve** (`analise\proxy.mp4`: H.264, que o WebView2 toca e pula bem). Sem a cópia leve, o
  editor refaz ela, como o de hoje.
- Cores e fontes continuam vindo de um lugar só (hoje `interface/tema.py`; nas telas novas, as variáveis do CSS).

## Etapas (uma por versão)
1. **Protótipo** (1.17.0, feito): a mesma tela em Electron, Tauri e pywebview para comparar; ficou o pywebview.
   Versão online só com uma live de demonstração, para ver o visual: um artifact do Claude.
2. **Editor novo, primeira parte** (1.17.0, feito): Vídeos longos → botão direito → "Editar no editor novo (em
   teste)". Abre a live já analisada, troca de versão, cortar / manter / acelerar, ajustar bordas, desfazer e
   **Salvar** (grava o `edicao.json` com o mesmo `GravadorLongo` do editor de antes, que guarda o
   `edicao.anterior.json`). Pergunta antes de fechar sem salvar.
3. **Editor novo completo**: marcadores (criar, mudar, apagar), "Criar Short daqui", "Cortar mais", episódios de uma
   live, introdução, análise automática da live sem análise e refazer a cópia leve. Quando estiver igual ao antigo e
   aprovado, o "Editar" passa a abrir o novo.
4. **Revisar os Shorts** (legendas ao vivo, falantes, música) na tela nova.
5. **Início, Vídeos longos e Publicação**. Início feito na 1.18.0 (layout "Grafite + Foco", cor laranja-fogo):
   abre pelo botão "Início novo (em teste)"; os passos que não são do editor ainda mandam fazer no Studio de antes.
6. **Reels e TikTok e Configurações**.
   **Feito na 1.19.0 (etapas 4, 5 e 6 de uma vez):** o Studio abre na interface nova. Telas Início, Shorts, Vídeos
   longos, Publicação, Reels e TikTok, Rodando agora e Configurações, e as janelas Revisar os Shorts (legenda),
   Revisar antes de publicar, Juntar partes, Excluir, Liberar espaço, Nova retrospectiva (desde a 1.21.0 em `web/retrospectiva.js`), Retrospectiva antiga e Contas do
   robô. Ainda só no Studio de antes (botão "Studio de antes" embaixo, na barra da esquerda): Pessoas e cores da
   legenda, Marcar câmera, Predefinições do Auto-Edit, Mudar pasta de trabalho, o Lote de Shorts, a timeline da
   legenda (mexer na palavra com o mouse, música do Short) e o resto do editor de vídeo da etapa 3. O Studio de
   antes também é quem baixa e instala a versão nova (o botão "Atualizar" abre ele já na atualização).
7. **Troca final** (1.30.0, feita): tudo o que só existia no Studio antigo passou para estas telas (atualizar, primeira vez,
   pasta de trabalho, placa NVIDIA, reportar bug, câmera, pessoas e cores, predefinições, lote, editor completo, episódios, som e
   corte do Short, analisar várias, pedir e colar a edição do Claude, arrastar vídeo) e o Tkinter foi apagado. Os testes de
   tela usam o navegador (Playwright).
