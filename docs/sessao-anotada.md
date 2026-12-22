# Roteiro das sessões anotadas

Dois roteiros curtos para a fase 1 do plano ("Jogar e decidir"). O jogo agora grava sozinho o
**registro por fase** (`%APPDATA%/Penumbra/sessao.jsonl`): tentativas, tempo, mortes por causa, trocas
de ser, paradoxos e FPS mínimo. Depois de jogar, `python -m tools.fases_dificeis` lista as fases da
mais difícil para a mais fácil (`--modo duo` para a noite de sofá). Anote à mão só o que o registro
não vê: onde morreu, o que confundiu, a música, as risadas.

Jogue o **executável** (`dist/Penumbra/Penumbra.exe` ou o zip da release), não `python -m penumbra.main`:
é o que quem baixar vai abrir.

## 1. Sessão anotada da 0.2.0 (sozinho)

Antes de qualquer divulgação. Do início ao fim, no solo; as três fases com **ECO** (13, 27, 30)
também no solo com eco (`E` no card).

Uma linha por fase:

| Fase | Tentativas | Onde morreu (e de quê: apagou, dissolveu, tocou o outro) | Paradoxos (eco) | Tempo aprox. | Nota |
|------|-----------|-------|-------|-------|------|
| 1 | | | — | | |
| 2 | | | — | | |
| … | | | | | |

No fim da sessão, responda:

- **Música:** alguma faixa cansa no laço? Em que capítulo? Dá para ouvir a emenda?
  E as novas: a do **menu**, a do **fim fundidos** (uníssono) e a do **fim separados** (contraponto)
  combinam com a tela? (Para ouvir as duas do fim, escolha uma, volte e escolha a outra.)
- **Falas:** alguma ficou longa, apareceu na hora errada ou não foi lida?
- **Eco:** o paradoxo foi entendido na primeira vez? A linha tracejada da Umbra até o eco que caiu
  ajudou a ver a causa? Usou o `TAB` (regravar de 1 s antes)?
- **Borda da luz:** o contorno entre o éter aceso e o apagado e o pino no chão da Lumen ajudam ou
  poluem a tela? Alguma morte por "parecia aceso"?
- **Menu:** o card "próxima" ajudou a saber por onde começar?
- **As 3 fases mais difíceis** e as **3 mais fáceis**, na sua ordem (é a ordem real de dificuldade
  que o registro por fase mede: compare com `python -m tools.fases_dificeis`).

## 2. Uma noite de sofá (duo)

Duas pessoas, as fases no modo **DOIS JOGADORES** (`TAB` na tela de modo). Hoje só 13, 27 e 30
mudam de forma no duo (marca `2P` no card); o objetivo é escolher as 6 a 8 que ganham variante.

Uma linha por fase:

| Fase | Quem carregou quem? (um joga, o outro espera) | Risada / briga (onde) | Terminou? | Merece variante de duo? (s/n, e por quê) |
|------|------|------|------|------|
| 1 | | | | |
| … | | | | |

Sinais para marcar "merece variante":

- a fase vira espera para um dos dois (é fase de um, com dois na tela);
- houve combinação falada ("vai agora!", "espera eu"), que é o co-op funcionando;
- o contato entre os dois (que aniquila os dois) foi o problema, e foi divertido de evitar.

No fim: a lista das 6 a 8 fases para a variante de duo, em ordem de prioridade. Ela vira a fase 2
do plano ("O co-op cresce"); cada variante nova precisa de solução jogada em
`tests/test_tape_echo.py` se também for ganhar o eco.
