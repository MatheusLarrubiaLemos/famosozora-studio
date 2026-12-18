<!-- Plano da troca da interface do Studio (Tkinter -> tela em HTML com pywebview): a decisao, como vai funcionar
     e as etapas, uma por versao. Atualize a lista de etapas quando uma ficar pronta. -->
# Interface nova (plano)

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
- Um **servidor só deste PC** (`127.0.0.1`) entrega as telas (HTML, CSS, JavaScript) e os dados. Hoje é o
  `prototipos/motor/servidor.py`; na etapa 2 ele vira parte do app (`app/`).
- A janela do pywebview roda como **processo separado** (regra do Studio: nada pesado dentro da tela). Assim, durante a
  troca, o Studio de hoje (Tkinter) abre as telas novas como janelas à parte, e as duas convivem.
- O player toca a **cópia leve** (`analise\proxy.mp4`: H.264, que o WebView2 toca e pula bem). Sem a cópia leve, o
  editor refaz ela, como o de hoje.
- Cores e fontes continuam vindo de um lugar só (hoje `interface/tema.py`; nas telas novas, as variáveis do CSS).

## Etapas (uma por versão)
1. **Protótipo** (1.17.0, feito): Início e editor só para ver e testar, sem gravar. `prototipos/`.
2. **Conferir o player no PC do canal**: abrir `prototipos/Prototipo pywebview.bat` com lives de verdade (uma longa)
   e ver se toca, pula e acelera bem. Se não tocar, o plano B é gerar a cópia leve num formato que o WebView2 aceite.
3. **Editor de vídeo novo de verdade**: grava o `edicao.json` (mesmas regras do `editor/arquivos.py`), marcadores,
   "Criar Short daqui", "Cortar mais", análise automática. O Studio de hoje ganha o botão "Abrir no editor novo"
   (o antigo continua lá até o novo estar aprovado).
4. **Revisar os Shorts** (legendas ao vivo, falantes, música) na tela nova.
5. **Início, Vídeos longos e Publicação**.
6. **Reels e TikTok e Configurações**.
7. **Troca final**: o `main.py` abre a interface nova; o Tkinter sai. Os testes de tela passam a usar o navegador
   (Playwright) no lugar do `test_telas.py`. O instalador confere se o WebView2 está instalado.

Cada etapa sai numa versão própria, com os testes passando e o Studio de hoje funcionando o tempo todo.
