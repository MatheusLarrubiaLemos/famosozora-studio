---
name: continuar-plano
description: Retoma o docs/PLANO SERIES.md de onde parou. Use quando o dono disser "continua o plano", "onde paramos" ou abrir uma conversa nova sobre ele.
---
1. git status e git log -10. Se houver mudança sem commit, entenda antes de seguir. Não descarte nada.
2. Leia a seção 17 de docs/PLANO SERIES.md e a seção da fase em andamento.
3. Rode python -m pytest e python -m ruff check app testes para saber se a base está boa.
4. Diga ao dono em 3 linhas: onde parou, o que falta na fase e o que depende dele. Depois continue.
5. Ao parar, atualize a seção 17: o que foi provado, o que não foi testado e o próximo passo exato.
