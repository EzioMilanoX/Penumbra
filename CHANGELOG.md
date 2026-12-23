# Changelog

As notas de cada versão, escritas para quem joga.

## Próxima versão (ainda não lançada)

- **Música no menu e no fim.** O menu tem a sua faixa, e o fim toca a da sua escolha: em uníssono se os dois se fundem, em contraponto se seguem dois.
- **A borda da luz.** Uma linha fina marca onde o éter aceso encontra o apagado, e um pino pequeno marca todo bloco que é chão da Lumen — dá para saber de quem é o chão sem depender só do brilho.
- **Paradoxo com causa.** No solo com eco, uma linha tracejada liga a Umbra (quem mexeu no passado) ao ponto onde o eco caiu.
- **Registro por fase.** O jogo anota, em `%APPDATA%/Penumbra/sessao.jsonl` (ao lado do progresso), cada fase jogada: tentativas, tempo, mortes por causa, trocas de ser, paradoxos e o FPS mínimo. Nada sai do seu computador.
- **Por onde começar.** No menu, a próxima fase não vencida do capítulo I aparece como "próxima", e o cursor abre nela. Nada fica trancado.
- **Por dentro: o eco no passo fixo da engine.** O tique fixo do solo com eco agora é o `FixedStep` da OuroborosEngine, no lugar do acumulador próprio, e o "regravar desde o paradoxo" corta a fita com o `Replay.truncated` da engine; o eco grava e reproduz exatamente como antes (há testes que jogam a mesma sessão com o código antigo e o novo, inclusive a 30, 60 e 144 Hz). Precisa da engine **v0.7.0** (a fixação no `pyproject.toml` sobe quando ela sair).

## v0.2.0 — Solo com eco (2026-11-26)

**Solo com eco** — as fases de dupla, sozinho, sem afrouxar nada
- Nas fases marcadas com **ECO** no card (13 · Sob o Vidro, 27 · Sem Rocha e 30 · A Fonte Aberta), aperte **E** em vez de ESPAÇO.
- Primeiro você joga a Lumen, e o jogo grava (até 60 s). **TAB** rebobina: agora você joga a Umbra, e a Lumen do passado — o eco — repete exatamente o que você fez. A fase é a versão de dois jogadores, sem as lâmpadas que facilitam o solo.
- Na tela, os pontinhos mostram o caminho que o eco ainda vai fazer.
- Se o que a Umbra faz agora desfaz o passado (apagar a luz de que o eco precisava, por exemplo), é um **paradoxo**: o mundo para, o ponto da falha fica marcado, e você escolhe entre tentar o presente de novo (ESPAÇO) ou regravar a Lumen a partir de um segundo antes dali (TAB).

**Música e falas**
- Cada capítulo tem a sua música de fundo, composta e sintetizada para o jogo. O volume dela fica em Opções → MÚSICA, separado do volume dos efeitos.
- O jogo agora fala: uma fala curta na entrada de cada capítulo (a primeira, antes da fase 1).

**Por dentro**
- Lint (ruff) configurado e limpo; nada muda para quem joga.

## v0.1.0 — Luz e Sombra (2026-11-19)

A primeira versão para jogar sem instalar nada: baixe o `Penumbra-windows.zip`, extraia e abra `Penumbra.exe`.

**O jogo**
- Dois seres que não podem se tocar e não avançam separados: a Lumen, que precisa de luz, e a Umbra, que precisa de sombra.
- **Trinta fases** em três capítulos (Aprender, Misturar e Especiais), todas abertas desde o início. Cada card mostra, com selos, o que você já fez nela.
- **Um ou dois jogadores** no mesmo teclado. No duo ninguém espera, e o contato entre os dois continua aniquilando os dois. Algumas fases mudam de forma quando há dois jogadores.
- Fragmentos para colecionar e conquistas.
- O fim faz uma pergunta, e o menu lembra o que você respondeu.
- Há algo que o jogo não conta.

**Como se joga**
- Menu: A/D escolhe, ESPAÇO confirma, ESC volta.
- Um jogador: A/D mover · ESPAÇO pular · S habilidade · TAB trocar de ser · R reiniciar · ESC menu.
- Dois jogadores: J1 = A/D, ESPAÇO, S, R · J2 = setas ←→, ↑, ↓, END.

**Sobre o executável**
- É uma pasta, não um arquivo só: mantenha o `Penumbra.exe` junto da pasta `_internal`.
- Ele não é assinado. Se o Windows avisar ("O Windows protegeu o computador"), clique em "Mais informações" → "Executar assim mesmo".
