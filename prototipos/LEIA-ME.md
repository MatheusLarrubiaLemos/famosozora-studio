<!-- Guia dos PROTOTIPOS da interface nova: o que sao, como abrir cada um e o que comparar. -->
# Protótipos da interface nova

Esta pasta tem **três versões da mesma tela nova** do Studio, para você comparar e escolher. A tela é a mesma nas
três, e o **motor** (o código em Python que faz o trabalho de verdade) também: **só muda a "moldura"**, o programa
que abre a janela.

O que tem no protótipo:
- **Início**: os seus projetos, com a capa, a duração e as etapas (transcrito, cortes, Shorts, publicado).
- **Editor de vídeo** (o do Auto-Edit): player, lista de cortes e linha do tempo (miniaturas, onda do som, sugestões,
  resultado e marcadores), troca de versão (Padrão, Enxuto...), "tocar como vai ficar" (pula o que sai e acelera o que
  acelera), desfazer e refazer.

As outras telas (Shorts, Publicação etc.) ainda não existem no protótipo.

**Ele só lê, nunca grava.** O que você muda no editor do protótipo fica só na memória: seus projetos continuam como
estão. Só abre no editor a live que já foi **analisada** pelo Auto-Edit no Studio. Se não tiver nenhuma, use a
**Live de demonstração**: o protótipo cria ela sozinho na primeira vez (leva 1 ou 2 minutos), numa pasta separada
(`%LOCALAPPDATA%\FamosoZora Studio\prototipo_demo`).

## Como abrir

Os três usam o modo desenvolvedor (o mesmo Python do `Studio (modo desenvolvedor).bat`). Dois cliques em:

| Arquivo | O que faz na primeira vez |
|---|---|
| `Prototipo pywebview.bat` | instala a biblioteca `pywebview` (alguns segundos) |
| `Prototipo Electron.bat` | baixa o Electron do GitHub oficial dele (uns 160 MB) |
| `Prototipo Tauri.bat` | precisa do programa já montado (veja abaixo) |

**Tauri:** o programa dele precisa ser montado (compilado) a partir do código em Rust. Para você não ter que instalar
o Rust, o GitHub monta sozinho: na aba **Actions** do repositório, abra **"Protótipos da interface"**, clique na
execução mais nova e baixe o arquivo **`prototipo-tauri`**. Extraia o `.exe` dentro de `prototipos\tauri\pronto\`
(crie a pasta `pronto`) e abra o `Prototipo Tauri.bat`. (Se você tiver o Rust instalado, o `.bat` monta sozinho.)

## O que comparar

A tela é igual nas três, então olhe a **moldura**:

1. **Tamanho**: quanto espaço cada uma ocupa (o Electron traz um navegador inteiro dentro dele).
2. **Memória**: com o editor aberto, veja no **Gerenciador de Tarefas** (`Ctrl+Shift+Esc`) quanto cada uma gasta.
   Some os processos dela: "Electron" / "famosozora-prototipo-tauri" / "Python", mais os "Microsoft Edge WebView2"
   no Tauri e no pywebview.
3. **Rapidez para abrir**: dos dois cliques até a tela aparecer.
4. **Fluidez**: arraste a linha do tempo, dê zoom (`Ctrl` + roda do mouse), toque o vídeo com "Tocar como vai ficar".
5. **O vídeo**: veja se o player toca e pula bem nas suas lives (ele toca a cópia leve, `analise\proxy.mp4`).

| | Electron | Tauri | pywebview |
|---|---|---|---|
| Linguagem da moldura | JavaScript | Rust | Python |
| Navegador | Chromium (vem junto) | Edge WebView2 (já vem no Windows) | Edge WebView2 (já vem no Windows) |
| Tamanho da moldura | ~250 MB | poucos MB | poucos MB (no Python que o Studio já tem) |
| Para mexer depois | Python + JavaScript | Python + Rust + JavaScript | Python + JavaScript (só nas telas) |

## Como é por dentro

- `motor/servidor.py`: o motor. Um servidorzinho só deste PC (`127.0.0.1:47615`) que entrega a tela e os dados,
  usando o código de verdade do Studio (`app/`): a conta do que sai e do que acelera é a mesma do editor de hoje
  (`autoedit/trechos.py`), e as versões vêm de `autoedit/versoes.py`. Ele se desliga sozinho quando a janela fecha.
- `motor/demo.py`: cria a Live de demonstração (vídeo do ffmpeg + análise de verdade do Auto-Edit, sem o Claude).
- `web/`: a tela (HTML, CSS e JavaScript): `app.js` (Início), `editor.js` (player e lista) e `timeline.js`
  (linha do tempo). As cores são as do Studio de hoje (`app/interface/tema.py`).
- `electron/`, `tauri/`, `pywebview/`: as três molduras. Cada uma liga o motor e abre a janela.
- `.github/workflows/prototipos.yml`: monta o `.exe` do Tauri no GitHub.

Para testar só a tela no navegador: `python prototipos/motor/servidor.py --sem-desligar` e abra
`http://127.0.0.1:47615`.
