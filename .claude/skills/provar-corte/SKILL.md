---
name: provar-corte
description: Prova que uma mudança nos cortes não perde gameplay. Use sempre que mexer em decidir_cortes, decidir_serie, categorias, papeis, pausas, costura ou no corretor.
---
1. Antes de mudar, guarde o plano de cortes das amostras com a versão atual.
2. Mude, gere de novo e compare trecho por trecho: o que passou a sair, o que voltou, e o motivo de cada um.
3. Tudo o que passou a sair precisa de um sinal que justifique. Sem sinal, a mudança está errada.
4. Rode os casos da seção 13.2 e, se o kit do dono existir neste PC, python -m qualidade.kit_cortes --conferir.
5. Escreva o resultado em números. "Parece melhor" não vale.
