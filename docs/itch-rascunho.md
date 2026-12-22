# Rascunho da página no itch.io

Rascunho local. **Nada foi publicado.** Antes de subir: a sessão anotada da 0.2.0 feita, os GIFs
gravados, e uma versão com a engine já versionada (o eco depende de um módulo da engine que ainda não
tem release; ver `CLAUDE.md`). A versão em inglês fica para quando o jogo tiver inglês.

## Configuração

- **Tipo:** jogo para baixar · **Preço:** gratuito (sem mínimo; doação opcional, se quiser)
- **Arquivo:** `Penumbra-windows.zip` da release, marcado como Windows. É uma pasta (onedir), não um
  executável único.
- **Gênero:** Puzzle · **Etiquetas:** `puzzle-platformer`, `local-co-op`, `co-op`, `2-player`,
  `light`, `shadows`, `singleplayer`, `minimalist`, `short`
- **Entrada:** teclado; controle (gamepad) · **Multijogador:** local, 2 jogadores, mesma tela
- **Idioma:** português (Brasil)
- **Publicar correções:** pelo `butler` (`butler push <pasta> <usuário>/penumbra:windows`), depois
  de configurar o canal na página. O token do butler fica fora do repositório.

## Mídia (a gravar)

Paleta própria nos GIFs, para não borrar a borda da luz (o éter aceso e o apagado precisam continuar
distintos depois da compressão). Conferir o preto da Umbra no vídeo comprimido.

1. **Capa (630×500):** os dois seres lado a lado sobre uma ponte meio acesa, meio apagada.
2. **GIF do duo:** duas pessoas atravessando uma fase de dupla (13 · Sob o Vidro, no modo 2P).
3. **GIF do eclipse:** a zona dourada colapsando com os dois em cima.
4. **GIF do paradoxo:** solo com eco, a Umbra apaga a ponte do eco, a tela congela com a linha da
   causa e o ponto marcado.
5. Duas capturas paradas: o menu de fases e a tela do fim.

## Texto da página

> **Penumbra** — Luz e Sombra: Dualidade
>
> Dois seres que não podem se tocar e não avançam separados.
> A **Lumen** precisa de luz: só pisa no éter aceso. A **Umbra** precisa de sombra: só pisa no
> apagado. Se os dois se encostam, os dois somem.
>
> Um puzzle-platformer curto, em 32 fases e três capítulos (Aprender, Misturar, Especiais), todas
> abertas desde o início.
>
> **Sozinho**, você comanda os dois e troca de ser com TAB.
> **A dois**, no mesmo teclado ou com controles, cada um leva um ser, e ninguém espera ninguém.
> **Solo com eco**: nas fases de dupla, você grava a Lumen, rebobina e joga a Umbra ao lado do seu
> próprio passado. Se o presente desfizer o passado, é um paradoxo.
>
> Música composta e sintetizada para o jogo, uma fala na porta de cada capítulo, fragmentos para
> colecionar, e um fim que faz uma pergunta.
>
> **Controles**
> Um jogador: A/D mover · ESPAÇO pular · S habilidade · TAB trocar de ser · R reiniciar · ESC pausa
> Dois jogadores: J1 = A/D, ESPAÇO, S · J2 = setas, ↑, ↓
> Solo com eco: E no card da fase (13, 27 e 30)
>
> **Como abrir**
> Extraia o zip inteiro e abra `Penumbra.exe` **dentro da pasta**: ele precisa da pasta `_internal`
> ao lado.
> O executável não é assinado. Se o Windows mostrar "O Windows protegeu o computador", clique em
> **Mais informações** e depois em **Executar assim mesmo**.
>
> O progresso fica salvo em `%APPDATA%/Penumbra/`.
>
> Feito sobre a OuroborosEngine, uma engine ECS em Python. Código aberto no GitHub.

(O manual completo, `docs/index.html`, tem as regras de cada terreno; dá para colar trechos dele
numa seção "Como funciona" se a página ficar curta.)
