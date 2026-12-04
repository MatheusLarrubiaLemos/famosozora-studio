---
description: Lança uma versão nova do Studio (bugs reportados, versão, CHANGELOG, testes, push na main)
argument-hint: "[número da versão, ex.: 1.13.1]"
---

<!-- Comando /lancar-versao: o passo a passo para lançar uma versão nova sem esquecer nada. -->

Vamos lançar uma versão nova do FamosoZora Studio. Versão pedida: **$ARGUMENTS** (se veio vazio, sugira o número
seguindo o padrão MAIOR.MENOR.CORREÇÃO do topo do `CHANGELOG.md` e pergunte antes de seguir).

Siga a ordem abaixo. Escreva tudo em português simples. Nada de atribuição ao Claude em commit, issue ou texto.

1. **Bugs reportados pelo app.** Liste as issues abertas com a etiqueta `bug-do-app` E as que têm a marca
   `<!-- relato-do-app: bug-do-app -->` no texto (`gh issue list --state open --label bug-do-app` e
   `gh issue list --state open --search "relato-do-app in:body"`). Para cada uma: leia o relato, investigue e
   corrija o que der. Anote cada conserto no `CHANGELOG.md` citando a issue (ex.: "(#42)"). O que não der para
   corrigir: diga por quê. NÃO feche nenhuma issue agora (só depois de o dono aprovar).
2. **Número da versão** em `app/versao.py`.
3. **`CHANGELOG.md`**: uma seção `## [X.Y.Z] - AAAA-MM-DD` no topo com TODAS as mudanças desde a última versão
   (`git log` desde o último Release ajuda). Se existir a seção "Próxima versão (em andamento)", ela vira esta seção.
   Confira que o texto sai certo com `python build/notas_da_versao.py X.Y.Z` (é o que vira as notas do Release).
4. **Conferir**: `python -m ruff check app testes`, `python -m black --check app testes` e `python -m pytest`.
   Se algo falhar, conserte antes de seguir: com teste falhando o GitHub não monta a versão.
5. **Mostrar ao dono** um resumo curto: versão, o que mudou, issues corrigidas e as que ficaram. **Pare e espere o
   "pode lançar".** Só então: commit e push na `main` (o GitHub Actions roda os testes, monta o instalador e
   publica o Release).
6. **Depois do Release no ar**, com o OK do dono: feche cada issue corrigida dizendo em qual versão o conserto saiu.
