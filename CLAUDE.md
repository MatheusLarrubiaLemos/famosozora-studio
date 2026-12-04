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
- **Antes de mexer numa área, leia a seção dela em `docs/ARQUITETURA.md`** (o mapa detalhado do projeto; ver a
  tabela abaixo). Mudou algo importante na estrutura? Atualize o `docs/ARQUITETURA.md`, não este arquivo.

---

# Resumo do projeto

App de Windows (Python 3.12 + Tkinter) que transforma as lives de gameplay do canal em **Shorts** e em
**episódios editados** (vídeo longo) e agenda no YouTube pelo Claude do PC. Código em `app/`, testes em `testes/`,
instalador em `build/`, guias em `docs/`. O detalhe "quero mudar X → abra Y" está no `README.md`.

## Onde está o detalhe (`docs/ARQUITETURA.md`)

| Vai mexer em... | Leia a seção |
|---|---|
| Caminhos, pastas, onde cada arquivo é gravado | "Dois jeitos de rodar" e "Onde cada coisa é gravada" |
| Telas, botões, janelas, processos, atualização | "Como as partes conversam" e "Design (1.13.0)" |
| Geração de Shorts, legendas, lote | "Shorts (detalhes)" |
| Chamar o Claude do PC, publicar no YouTube | "Claude no PC" |
| Episódio, cortes de pausa | "Vídeo longo" |
| Auto-Edit, editor de vídeo, `edicao.json` | "Auto-Edit e editor de vídeo" |
| Reels e TikTok | "Reels e TikTok (1.12.0)" |
| Problemas estranhos no Windows | "Armadilhas conhecidas" |

## Regras que valem para todo o código
- Passo pesado (ffmpeg, Whisper, cópia de vídeo) = processo separado com `rodar_script(...)`; trabalho curto da tela
  com `utilidades.em_segundo_plano`. Nunca rodar isso direto num botão.
- Janela nova = `telas.nova_janela(pai)`, nunca `tk.Toplevel`.
- JSON sempre com `gravar_json`; mídia nunca é apagada de vez (vai para a Lixeira, `nucleo/limpeza.py`).
- `subprocess` chamado da tela precisa de `creationflags=CREATE_NO_WINDOW` (`nucleo/video.SEM_JANELA`).
- Cor e fonte só de `interface/tema.py` (um teste procura cor/fonte solta).

## Testes e conferência
- `python -m pytest` = rápidos; `python -m pytest -m lento` = de ponta a ponta e telas (no Linux, com `xvfb-run`).
- `python -m ruff check app testes` e `python -m black app testes` (linha de 120). Um hook do Claude Code
  (`.claude/hooks/formatar.py`) já roda o black e o ruff sozinho em cada arquivo `.py` editado.
- Os testes precisam passar no Windows (a máquina do GitHub é Windows).

## Lançar uma versão
Use o comando **`/lancar-versao`** (`.claude/commands/lancar-versao.md`): ele segue a ordem certa (bugs reportados →
`app/versao.py` → `CHANGELOG.md` → testes → push na `main`). Push na `main` com versão nova = o GitHub Actions monta o
instalador e publica o Release. Mudou a versão sem querer lançar? Não faça push na `main`.
