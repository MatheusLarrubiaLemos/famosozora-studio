<!-- Guia do PROTOTIPO da interface nova (pywebview): o que e, como abrir e o que conferir. -->
# Protótipo da interface nova

Esta pasta tem a **tela nova** do Studio (em HTML) aberta pelo **pywebview**, a moldura escolhida para a troca da
interface (o plano inteiro está em `docs/INTERFACE_NOVA.md`). O **motor** é o código de verdade do Studio, em Python.
Na 1.17.0 também existiram versões em Electron e Tauri para comparar; elas saíram depois da escolha (estão no
histórico do GitHub).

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

Dois cliques em `Prototipo pywebview.bat`. Ele usa o modo desenvolvedor (o mesmo Python do
`Studio (modo desenvolvedor).bat`) e, na primeira vez, instala a biblioteca `pywebview` (alguns segundos).

## O que conferir (etapa 2 do plano)

Abra no editor uma live **sua**, de preferência uma longa, e veja se o player toca, pula (clique na linha do tempo)
e acelera bem com "Tocar como vai ficar" ligado. Ele toca a cópia leve (`analise\proxy.mp4`).

## Como é por dentro

- `motor/servidor.py`: o motor. Um servidorzinho só deste PC (`127.0.0.1:47615`) que entrega a tela e os dados,
  usando o código de verdade do Studio (`app/`): a conta do que sai e do que acelera é a mesma do editor de hoje
  (`autoedit/trechos.py`), e as versões vêm de `autoedit/versoes.py`. Ele se desliga sozinho quando a janela fecha.
- `motor/demo.py`: cria a Live de demonstração (vídeo do ffmpeg + análise de verdade do Auto-Edit, sem o Claude).
- `web/`: a tela (HTML, CSS e JavaScript): `app.js` (Início), `editor.js` (player e lista) e `timeline.js`
  (linha do tempo). As cores são as do Studio de hoje (`app/interface/tema.py`).
- `pywebview/abrir.py`: a moldura. Liga o motor dentro do mesmo programa e abre a janela.

Para testar só a tela no navegador: `python prototipos/motor/servidor.py --sem-desligar` e abra
`http://127.0.0.1:47615`.
