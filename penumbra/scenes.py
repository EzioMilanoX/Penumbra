"""
As cenas de Penumbra e o fluxo entre elas.

`PenumbraScene` substitui a `GameplayScene` padrao no topo da pilha (via
`GameLoop.reset_scenes`) mas nao duplica nada dela -- `GameplayScene` e
documentada como stateless e reutilizavel exatamente pra isso, entao o
`render` daqui e uma delegacao direta. O que estas cenas acrescentam e
apenas: quando `world.step()` NAO deve ser chamado, e o que aparece na tela
quando o mundo esta parado.

Trocar de fase e recomecar sao feitos aqui, entre dois `step()`, e nunca de
dentro de um `ISystem`: reposicionar um ser no meio da cadeia
`PhysicsSystem -> TileCollisionSystem -> GravitySystem` invalidaria a
reconstrucao de posicao pre-movimento que o `TileCollisionSystem` faz.

Input das cenas e lido DIRETO do `IInputProvider`, nao por um `ISystem`: o
menu existe justamente enquanto o `World` nao esta rodando, e um sistema so
roda dentro de `world.step()`.
"""
from __future__ import annotations

from ouroboros.bootstrap.game_loop import GameLoop
from ouroboros.bootstrap.scene import GameplayScene, IScene
from ouroboros.core.world import World
from ouroboros.interfaces.input_provider import IInputProvider
from ouroboros.interfaces.renderer import IRenderer

from penumbra import achievements
from penumbra import audio as audio_ids
from penumbra.levels import LevelCatalog
from penumbra.menu import (
    INTERLUDE_LINE_SECONDS,
    MAIN_ACHIEVEMENTS,
    MAIN_OPTIONS,
    MAIN_PLAY,
    OPTION_ERASE,
    OPTION_FULLSCREEN,
    OPTION_MUSIC,
    OPTION_SOUND,
    OPTION_VOLUME,
    AchievementsScreen,
    EndingScreen,
    InterludeScreen,
    LevelCardGrid,
    MainMenuScreen,
    MenuChrome,
    OptionsScreen,
    PauseScreen,
    TitleScreen,
    interlude_done,
)
from penumbra.progress import Progress
from penumbra.session import MODE_DUO, MODE_ECHO, MODE_SOLO, LevelRecord
from penumbra.state import (
    OUTCOME_COMPLETE,
    OUTCOME_PLAYING,
    TAPE_RECORD,
    TAPE_REPLAY,
    DualityState,
    LevelRuntime,
)
from penumbra.terrain import Terrain
from penumbra.tuning import DualityTuning

_DISMISS_ACTIONS = ("jump", "ability", "switch")

_PANEL = (12, 12, 18, 236)
_RULE = (58, 56, 72, 255)
_TEXT = (206, 208, 224, 255)
_TEXT_DIM = (128, 130, 148, 255)
_TEXT_FAINT = (100, 102, 120, 255)
_GOLD = (247, 214, 138, 255)
_GOLD_DIM = (150, 122, 66, 255)


class PenumbraFlow:
    """
    Dono das transicoes: menu -> fase -> menu.

    Existe porque as duas cenas precisam saber uma da outra e nenhuma das
    duas deveria conhecer a outra diretamente. Guarda tambem o progresso da
    sessao (quais fases foram vencidas) -- estado de META, nao de simulacao,
    e por isso fora do `DualityState`: o `World` nao tem opiniao sobre o que
    o jogador ja terminou.
    """

    def __init__(
        self,
        game_loop: GameLoop,
        runtime: LevelRuntime,
        state: DualityState,
        catalog: LevelCatalog,
        tuning: DualityTuning,
        input_provider: IInputProvider,
        preview_terrain: Terrain,
        audio=None,
        backdrop=None,
        progress: Progress | None = None,
        tape=None,
        music=None,
        interludes=None,
        session_log=None,
    ) -> None:
        self._game_loop = game_loop
        self.record = LevelRecord(session_log, catalog, state)
        """O registro por fase (`penumbra.session`). Sem `session_log` conta e
        nao grava -- e assim que os testes e o headless o veem."""
        self.music = music
        """`penumbra.audio.PenumbraMusic`, ou `None` (testes, headless)."""
        self.interludes = dict(interludes or {})
        """Capitulo -> `penumbra.story.Interlude`: o que o jogo diz ao entrar
        nele. Vazio, as fases se seguem como sempre se seguiram."""
        self.tape = tape
        """O solo com eco (`penumbra.tape.TapeSession`), ou `None` quando quem
        monta o fluxo nao o oferece -- o resto do fluxo nao depende dele."""
        self._runtime = runtime
        self._state = state
        self._catalog = catalog
        self.audio = audio
        self.progress = progress if progress is not None else Progress(catalog.count)
        self._clean_run = True
        """A tentativa corrente chegou ate aqui sem morte e sem `R`. Vive no
        fluxo e nao no `DualityState` porque atravessa RESETS -- e a memoria
        de que houve um reset que a conquista reconhece."""
        self.unlocked: list[str] = []
        """Conquistas destravadas na ultima vitoria, pro menu anunciar."""
        # Guardado tambem aqui, e nao so repassado as cenas: `flow.pads` e
        # lido pelas telas que ENSINAM os controles, e elas perguntam ao
        # fluxo, nao ao provider.
        self._input = input_provider
        # O fundo e um campo continuo desenhado ANTES do mundo. Mora no fluxo
        # porque DUAS cenas desenham o mundo -- a fase e a pausa por cima dela
        # -- e a ordem "fundo, depois mundo" tem de existir num lugar so.
        self.backdrop = backdrop
        self.title = TitleScene(self, input_provider)
        self.menu = MenuScene(self, catalog, preview_terrain, input_provider)
        self.gameplay = PenumbraScene(self, runtime, state, tuning, input_provider)
        self.ending = EndingScene(self, input_provider)
        self.pause = PauseScene(self, input_provider)
        self.main = MainMenuScene(self, input_provider)
        self.achievements = AchievementsScene(self, input_provider)
        self.options = OptionsScene(self, input_provider)
        self.echo = EchoScene(self, tape, state, tuning, input_provider) if tape is not None else None
        self.interlude = InterludeScene(self, input_provider)
        self.title.duo = self.progress.duo
        self.apply_audio_settings()

    def show_main(self) -> None:
        """A raiz. O jogo abria na escolha de MODO, que e um passo do caminho
        e nao uma raiz -- e por isso nao havia porta nenhuma pras conquistas,
        pras opcoes nem pra sair."""
        self.record.leave()
        self.play_menu_music()
        self._game_loop.reset_scenes(self.main)

    def show_achievements(self) -> None:
        self._game_loop.reset_scenes(self.achievements)

    def show_options(self) -> None:
        self.options.restart()
        self._game_loop.reset_scenes(self.options)

    def apply_audio_settings(self) -> None:
        """Leva som e volume do progresso pro motor. Chamado na abertura e a
        cada ajuste -- o `PenumbraAudio` nao le o progresso sozinho, pra que
        o audio continue removivel sem que nada mais saiba disso."""
        if self.music is not None:
            self.music.apply(self.progress.sound_on, self.progress.music_volume)
        if self.audio is None:
            return
        self.audio.enabled = bool(self.progress.sound_on) and self.audio.has_engine
        self.audio.volume = float(self.progress.volume)

    def play_menu_music(self) -> None:
        """A faixa do menu: a raiz, a escolha de modo e a grade de fases. Ela
        nao recomeca ao andar entre essas telas (`PenumbraMusic.play`)."""
        if self.music is not None:
            self.music.play_menu()

    def play_ending_music(self, choice: str) -> None:
        """A faixa do fim escolhido: unissono se fundir, contraponto se
        seguirem dois."""
        if self.music is not None:
            self.music.play_ending(choice)

    def play_chapter_music(self, level_index: int) -> None:
        if self.music is not None:
            self.music.play_chapter(self._catalog.at(level_index).chapter)

    # ------------------------------------------------------------------
    # as falas entre capitulos
    # ------------------------------------------------------------------

    def enter_level(self, level_index: int) -> None:
        """Escolher uma fase no menu. A primeira fase, nunca vencida, abre
        com o prologo: quem chega ao jogo pela primeira vez ouve do que ele e
        sobre antes de aprender a primeira regra."""
        if level_index == 0 and not self.progress.completed[0] and 1 in self.interludes:
            self.show_interlude(1, then_level=0)
        else:
            self.start_level(level_index)

    def show_interlude(self, chapter: int, then_level: int) -> None:
        """A fala de entrada de um capitulo, e depois a fase `then_level`.
        A musica do capitulo ja comeca aqui: a fala e a porta dele."""
        self._stop_tape()
        if self.music is not None:
            self.music.play_chapter(chapter)
        self.interlude.restart(self.interludes[chapter], then_level)
        self._game_loop.reset_scenes(self.interlude)

    def erase_progress(self) -> None:
        """Apaga tudo menos os ajustes: quem apaga o progresso raramente
        quer o volume de volta no padrao."""
        progress = self.progress
        progress.completed = [False] * progress.level_count
        progress.shards = [False] * progress.level_count
        progress.achievements = set()
        progress.ending_choice = None
        progress.save()

    def show_title(self) -> None:
        self.record.leave()
        self.play_menu_music()
        self._game_loop.reset_scenes(self.title)

    def show_menu(self, message: str = "") -> None:
        self._stop_tape()
        self.record.leave()
        self.menu.message = message
        self.menu.focus_suggested_once(self.completed)
        self.play_menu_music()
        self._game_loop.reset_scenes(self.menu)

    def show_ending(self) -> None:
        """Depois da ultima fase. Nao e uma tela de parabens: e a pergunta que
        o jogo passou dezoito fases fazendo sem dizer em voz alta."""
        self.ending.restart()
        self._game_loop.reset_scenes(self.ending)

    @property
    def completed(self) -> list[bool]:
        return self.progress.completed

    @property
    def shards(self) -> list[bool]:
        return self.progress.shards

    @property
    def ending_choice(self) -> str | None:
        return self.progress.ending_choice

    @ending_choice.setter
    def ending_choice(self, value: str | None) -> None:
        self.progress.ending_choice = value
        self.progress.save()

    @property
    def source_is_whole(self) -> bool:
        """Todos os fragmentos apanhados.

        Nao se funde uma fonte que nunca foi remontada -- e essa e a unica
        consequencia que os fragmentos tem, e a razao de eles existirem. Nao
        e tranca: nenhuma fase fica bloqueada, e da pra voltar, apanhar os
        que faltam e refazer a escolha."""
        return all(self.progress.shards)

    def play(self, sound_id: str, volume: float = 1.0) -> None:
        """Som de interface. As cenas rodam com o mundo PARADO, fora de
        qualquer `world.step()`, entao elas nao passam pelo `AudioSystem`."""
        if self.audio is not None:
            self.audio.play(sound_id, volume)

    @property
    def duo(self) -> bool:
        """Um ou dois jogadores. Mora na tela de titulo -- e a primeira
        decisao da sessao, e a tela que a apresenta e a dona dela. Nao vive
        no `DualityState` porque e escolha de SESSAO, nao de partida: trocar
        de fase nao devia devolver o jogador ao modo solo."""
        return self.title.duo

    def draw_world(self, world: World, renderer: IRenderer, gameplay) -> None:
        """Fundo, depois mundo. O fundo e o unico desenho de Penumbra que nao
        sai de uma entidade: e um campo de 28 x 17 que a engine estica com
        filtragem bilinear, e ele tem de ir por baixo de tudo."""
        if self.backdrop is not None:
            self.backdrop.draw(renderer)
        gameplay.render(world, renderer)

    @property
    def pads(self) -> int:
        """Quantos controles estao ligados agora.

        As telas que ENSINAM os controles leem isto: e a unica hora em que
        quem joga ainda esta decidindo o que fazer com as maos, e alguem com
        o controle na mao lendo "ESPACO pular" conclui que o controle nao
        funciona -- quando ele funciona.

        `IInputProvider.connected_pads` responde 0 por default, entao o
        provider nulo dos testes headless nao precisa saber de nada."""
        return self._input.connected_pads()

    def toggle_duo(self) -> None:
        self.title.duo = not self.title.duo
        self.progress.duo = self.title.duo
        self.progress.save()

    @property
    def summary(self):
        """(fases vencidas, fragmentos apanhados, total) -- a tela de titulo
        mostra isso pra que voltar ao jogo depois de um tempo diga, de cara,
        onde voce parou."""
        return (sum(1 for done in self.completed if done),
                sum(1 for got in self.shards if got),
                len(self.completed))

    @property
    def current_level_name(self) -> str:
        return self._catalog.at(self._state.level_index).name

    def show_pause(self) -> None:
        """Empilha a pausa POR CIMA da fase, em vez de trocar de cena: o
        mundo fica exatamente onde estava e volta sem recarregar nada.

        Antes, ESC no meio da fase voltava ao menu e custava a tentativa --
        nao havia como so PARAR."""
        self.pause.restart()
        self._game_loop.push_scene(self.pause)

    def resume(self) -> None:
        self._game_loop.pop_scene()

    def restart_level(self) -> None:
        self._clean_run = False
        self.record.restart()
        if self.echo_active:
            self.tape.restart()   # o passo corrente do laco, nao a fase inteira
        else:
            self._runtime.reset()
        self.resume()

    # ------------------------------------------------------------------
    # solo com eco
    # ------------------------------------------------------------------

    @property
    def echo_active(self) -> bool:
        return self.tape is not None and self.tape.active

    def can_echo(self, level_index: int) -> bool:
        """O eco e um modo do SOLO, e so nas fases conferidas em laco. Em dois
        jogadores ele nao tem sentido: o parceiro ja e o outro tempo."""
        return (self.tape is not None and not self.duo
                and self._catalog.at(level_index).has_echo)

    def start_echo(self, level_index: int) -> None:
        """Abre a fase no laco: a versao do DUO, gravando a Lumen."""
        self._clean_run = True
        self.unlocked = []
        self.tape.start(level_index)
        self.record.begin(level_index, MODE_ECHO)
        self.play_chapter_music(level_index)
        self._game_loop.reset_scenes(self.echo)

    def _stop_tape(self) -> None:
        if self.echo_active:
            self.tape.stop()
            self._state.duo = self.duo

    def note_echo(self) -> None:
        """O Instante. Concede a conquista escondida e grava na hora -- um
        segredo que so valesse ao terminar a fase se perderia junto com a
        primeira morte depois dele."""
        fresh = achievements.ECHO not in self.progress.achievements
        self.progress.achievements.add(achievements.ECHO)
        if fresh:
            self.progress.save()
        self.play(audio_ids.ECHO, 1.0)

    def note_failure(self) -> None:
        """Morreu ou reiniciou: a tentativa deixa de ser limpa. Chamado pela
        cena, que e quem ve o desfecho."""
        self._clean_run = False

    def start_level(self, level_index: int) -> None:
        self._stop_tape()
        self._clean_run = True
        self.unlocked = []
        # O modo entra ANTES do load: a mesma fase pode ser um problema
        # diferente nos dois, e `LevelRuntime.load` escolhe a variante pelo
        # `state.duo`. Na ordem inversa, o duo comecava na fase do solo.
        self._state.duo = self.duo
        self._runtime.load(level_index)
        self.record.begin(level_index, MODE_DUO if self.duo else MODE_SOLO)
        self.play_chapter_music(level_index)
        self._game_loop.reset_scenes(self.gameplay)

    def finish_level(self, level_index: int) -> None:
        """Marca como vencida e segue pra proxima. Depois da ultima, volta ao
        menu -- em vez de reiniciar o ciclo em silencio, como fazia antes.

        O fragmento e registrado aqui, e nao no instante em que e apanhado:
        so conta se a fase foi CONCLUIDA com ele. Pegar e morrer nao vale --
        senao o desvio deixaria de ser um risco."""
        self.record.finish(won=True)
        self.progress.completed[level_index] = True
        if self._state.shard_collected:
            self.progress.shards[level_index] = True
        self.unlocked = achievements.evaluate(
            self._catalog, self.progress, level_index, self._state,
            clean_run=self._clean_run, duo=self.duo,
        )
        self.progress.save()
        if level_index + 1 < self._catalog.count:
            following = level_index + 1
            chapter = self._catalog.at(following).chapter
            # Cruzou a borda de um capitulo: o jogo fala antes da fase.
            if chapter != self._catalog.at(level_index).chapter and chapter in self.interludes:
                self.show_interlude(chapter, then_level=following)
            else:
                self.start_level(following)
        else:
            self.show_ending()

    def quit(self) -> None:
        self.record.close()
        self._game_loop.stop()

    @property
    def hud_visible(self) -> bool:
        """O HUD e um callback GLOBAL de `GameLoop.set_on_draw_ui` (roda
        independente da cena no topo), entao ele precisa saber quando calar a
        boca -- senao desenha a faixa de rodape e os medidores dos seres por
        cima do menu."""
        scene = self._game_loop.current_scene
        return scene is self.gameplay or (self.echo is not None and scene is self.echo)


class MainMenuScene(IScene):
    """
    A raiz: jogar, conquistas, opcoes, sair.

    O jogo abria direto na escolha de modo, e ESC ali fechava a janela --
    nao havia porta nenhuma pras conquistas nem pras opcoes, e a unica saida
    era um atalho que ninguem descobriria. A escolha de modo continua
    existindo; virou o passo seguinte a "JOGAR", que e o que ela sempre foi.

    Nao chama `world.step()`: o mundo fica parado.
    """

    def __init__(self, flow: PenumbraFlow, input_provider: IInputProvider) -> None:
        self._flow = flow
        self._input = input_provider
        self._screen = MainMenuScreen()

    @property
    def screen(self) -> MainMenuScreen:
        return self._screen

    def update(self, world: World, delta_time: float) -> None:
        del world, delta_time
        if self._input.is_action_pressed("menu_up"):
            self._screen.move(-1)
            self._flow.play(audio_ids.MENU_MOVE, 0.5)
        if self._input.is_action_pressed("menu_down"):
            self._screen.move(1)
            self._flow.play(audio_ids.MENU_MOVE, 0.5)

        if self._input.is_action_pressed("quit"):
            self._flow.quit()
            return
        if not self._input.is_action_pressed("jump"):
            return

        self._flow.play(audio_ids.MENU_PICK, 0.7)
        chosen = self._screen.selected
        if chosen == MAIN_PLAY:
            self._flow.show_title()
        elif chosen == MAIN_ACHIEVEMENTS:
            self._flow.show_achievements()
        elif chosen == MAIN_OPTIONS:
            self._flow.show_options()
        else:
            self._flow.quit()

    def render(self, world: World, renderer: IRenderer) -> None:
        del world
        completed, _, total = self._flow.summary
        self._screen.draw(
            renderer, completed, total,
            len(self._flow.progress.achievements), len(achievements.CATALOG),
            ending=self._flow.ending_choice or "",
        )


class AchievementsScene(IScene):
    """So mostra. A unica tecla e ESC, porque nao ha nada a decidir aqui."""

    def __init__(self, flow: PenumbraFlow, input_provider: IInputProvider) -> None:
        self._flow = flow
        self._input = input_provider
        self._screen = AchievementsScreen()

    def update(self, world: World, delta_time: float) -> None:
        del world, delta_time
        if self._input.is_action_pressed("quit") or self._input.is_action_pressed("jump"):
            self._flow.show_main()

    def render(self, world: World, renderer: IRenderer) -> None:
        del world
        _, shards, total = self._flow.summary
        self._screen.draw(renderer, self._flow.progress.achievements, shards, total)


class OptionsScene(IScene):
    """
    Som, volume, tela cheia e apagar progresso.

    Grava a cada mudanca em vez de ao sair: fechar o jogo pela janela nao
    passa por aqui, e um ajuste perdido por causa disso seria exatamente o
    tipo de coisa que o jogador nao reporta -- so deixa de mexer.

    A tela cheia e aplicada no `render`, que e o unico lugar com o renderer
    em maos; `set_fullscreen` e idempotente, entao comparar com o estado ja
    aplicado basta pra nao recriar a janela sessenta vezes por segundo.
    """

    def __init__(self, flow: PenumbraFlow, input_provider: IInputProvider) -> None:
        self._flow = flow
        self._input = input_provider
        self._screen = OptionsScreen()
        self._applied_fullscreen = None

    @property
    def screen(self) -> OptionsScreen:
        return self._screen

    def restart(self) -> None:
        self._screen = OptionsScreen()

    def update(self, world: World, delta_time: float) -> None:
        del world, delta_time
        progress, screen = self._flow.progress, self._screen

        if self._input.is_action_pressed("menu_up"):
            screen.move(-1)
            self._flow.play(audio_ids.MENU_MOVE, 0.5)
        if self._input.is_action_pressed("menu_down"):
            screen.move(1)
            self._flow.play(audio_ids.MENU_MOVE, 0.5)

        if self._input.is_action_pressed("quit"):
            self._flow.show_main()
            return

        step = 0
        if self._input.is_action_pressed("move_left"):
            step = -1
        elif self._input.is_action_pressed("move_right"):
            step = 1

        if step and screen.selected == OPTION_VOLUME:
            progress.volume = min(1.0, max(0.0, progress.volume + 0.1 * step))
            self._flow.apply_audio_settings()
            self._flow.play(audio_ids.MENU_PICK, 0.8)   # ouvir o que se ajusta
            progress.save()
            return
        if step and screen.selected == OPTION_MUSIC:
            progress.music_volume = min(1.0, max(0.0, progress.music_volume + 0.1 * step))
            self._flow.apply_audio_settings()
            # Ouvir o que se ajusta, aqui tambem: se nada esta tocando (som
            # religado agora, faixa ausente), a do menu volta.
            music = self._flow.music
            if music is not None and music.current is None:
                music.play_menu()
            progress.save()
            return
        if step and screen.selected in (OPTION_SOUND, OPTION_FULLSCREEN):
            self._toggle(screen.selected)
            return

        if self._input.is_action_pressed("jump"):
            self._confirm(screen.selected)

    def _toggle(self, row: int) -> None:
        progress = self._flow.progress
        if row == OPTION_SOUND:
            progress.sound_on = not progress.sound_on
            self._flow.apply_audio_settings()
            self._flow.play(audio_ids.MENU_PICK, 0.7)
        elif row == OPTION_FULLSCREEN:
            progress.fullscreen = not progress.fullscreen
        progress.save()

    def _confirm(self, row: int) -> None:
        screen = self._screen
        if row == OPTION_ERASE:
            if not screen.confirm_erase:
                # Um menu que apaga trinta fases num toque e hostil. O
                # segundo ESPAÇO existe pra que a intencao seja dita duas
                # vezes, com o aviso na tela entre as duas.
                screen.confirm_erase = True
                self._flow.play(audio_ids.MENU_MOVE, 0.6)
                return
            screen.confirm_erase = False
            self._flow.erase_progress()
            self._flow.play(audio_ids.FAIL, 0.7)
            return
        self._toggle(row)

    def render(self, world: World, renderer: IRenderer) -> None:
        del world
        progress = self._flow.progress
        if self._applied_fullscreen != progress.fullscreen:
            renderer.set_fullscreen(progress.fullscreen)
            self._applied_fullscreen = progress.fullscreen
        completed, _, total = self._flow.summary
        self._screen.draw(renderer, progress.sound_on, progress.volume,
                          progress.fullscreen, completed, total, music=progress.music_volume)


class TitleScene(IScene):
    """
    Abertura: escolher entre um e dois jogadores, com dois botoes grandes.

    Antes o modo era um atalho de TAB no canto do menu de fases -- quem nunca
    leu o rodape jamais descobriria que o jogo tem multiplayer local. Aqui
    ele e a primeira pergunta que o jogo faz.
    """

    def __init__(self, flow: PenumbraFlow, input_provider: IInputProvider) -> None:
        self._flow = flow
        self._input = input_provider
        self._screen = TitleScreen()

    @property
    def duo(self) -> bool:
        return self._screen.duo

    @duo.setter
    def duo(self, value: bool) -> None:
        self._screen.duo = value

    def update(self, world: World, delta_time: float) -> None:
        del world, delta_time
        if self._input.is_action_pressed("move_left"):
            self._screen.move(-1)
        if self._input.is_action_pressed("move_right"):
            self._screen.move(1)
        if self._input.is_action_pressed("switch"):
            self._flow.toggle_duo()
        if self._input.is_action_pressed("jump"):
            self._flow.play(audio_ids.MENU_PICK, 0.7)
            self._flow.show_menu()
        elif self._input.is_action_pressed("quit"):
            self._flow.show_main()

    def render(self, world: World, renderer: IRenderer) -> None:
        del world
        completed, shards, total = self._flow.summary
        self._screen.draw(
            renderer, completed, shards, total,
            achievements=len(self._flow.progress.achievements),
            achievement_total=len(achievements.CATALOG),
            pads=self._flow.pads,
        )


class PauseScene(IScene):
    """
    Parar sem perder a tentativa.

    Fica EMPILHADA por cima da fase (`push_scene`), nao no lugar dela: o
    mundo congela onde estava e volta sem recarregar nada. Por isso ela
    tambem desenha a fase por baixo do proprio painel -- o `GameLoop`
    renderiza so o topo da pilha.

    Nao chama `world.step()`, que e o que "pausa" quer dizer aqui.
    """

    def __init__(self, flow: PenumbraFlow, input_provider: IInputProvider) -> None:
        self._flow = flow
        self._input = input_provider
        self._screen = PauseScreen()
        self._gameplay = GameplayScene()

    def restart(self) -> None:
        self._screen.selected = 0

    @property
    def screen(self) -> PauseScreen:
        return self._screen

    def update(self, world: World, delta_time: float) -> None:
        del world, delta_time
        if self._input.is_action_pressed("menu_up"):
            self._screen.move(-1)
            self._flow.play(audio_ids.MENU_MOVE, 0.5)
        if self._input.is_action_pressed("menu_down"):
            self._screen.move(1)
            self._flow.play(audio_ids.MENU_MOVE, 0.5)

        if self._input.is_action_pressed("quit"):
            self._flow.resume()
            return
        if not self._input.is_action_pressed("jump"):
            return

        self._flow.play(audio_ids.MENU_PICK, 0.6)
        chosen = self._screen.selected
        if chosen == 0:
            self._flow.resume()
        elif chosen == 1:
            self._flow.restart_level()
        else:
            self._flow.resume()
            self._flow.show_menu()

    def render(self, world: World, renderer: IRenderer) -> None:
        self._flow.draw_world(world, renderer, self._gameplay)
        self._screen.draw(renderer, self._flow.current_level_name, self._flow.duo)


class EndingScene(IScene):
    """
    A escolha do fim, e o epilogo dela.

    Duas telas numa: a pergunta, e depois a consequencia escrita. O ESPACO
    serve as duas -- confirmar e, no segundo toque, voltar ao menu -- porque
    um epilogo que exigisse outra tecla faria o jogador procurar qual.

    Nao chama `world.step()`: o mundo fica parado onde a ultima fase parou.
    """

    def __init__(self, flow: PenumbraFlow, input_provider: IInputProvider) -> None:
        self._flow = flow
        self._input = input_provider
        self._screen = EndingScreen()

    def restart(self) -> None:
        self._screen = EndingScreen()

    @property
    def screen(self) -> EndingScreen:
        return self._screen

    def update(self, world: World, delta_time: float) -> None:
        del world, delta_time
        screen = self._screen
        if self._input.is_action_pressed("move_left"):
            screen.move(-1)
        if self._input.is_action_pressed("move_right"):
            screen.move(1)
        if self._input.is_action_pressed("jump"):
            if screen.confirmed:
                self._flow.show_menu()
            else:
                screen.confirmed = True
                self._flow.ending_choice = screen.choice
                self._flow.play_ending_music(screen.choice)
        elif self._input.is_action_pressed("quit"):
            self._flow.show_menu()

    def render(self, world: World, renderer: IRenderer) -> None:
        del world
        _, shards, total = self._flow.summary
        self._screen.draw(renderer, shards, total)


class MenuScene(IScene):
    """
    Selecao de fase em grade de cards, com a fase desenhada em miniatura.

    Nenhuma fase e trancada: com fases curtas, poder repetir a que ensinou
    uma mecanica vale mais que a cerimonia de desbloquear -- e cada card ja
    diz, com selos, o que voce fez nela.

    Nao chama `world.step()`: o mundo fica exatamente onde estava.
    """

    def __init__(
        self,
        flow: PenumbraFlow,
        catalog: LevelCatalog,
        preview_terrain: Terrain,
        input_provider: IInputProvider,
    ) -> None:
        self._flow = flow
        self._input = input_provider
        self._grid = LevelCardGrid(catalog, preview_terrain)
        self._chrome = MenuChrome()
        self._focused = False
        """O cursor ja foi posto na fase sugerida nesta sessao. So na PRIMEIRA
        abertura: depois disso o cursor e do jogador, e voltar de uma fase
        para o menu nao pode arrasta-lo de volta para o capitulo I."""

    def focus_suggested_once(self, completed: list[bool]) -> None:
        if not self._focused:
            self._focused = True
            self._grid.focus_suggested(completed)

    @property
    def message(self) -> str:
        return self._chrome.message

    @message.setter
    def message(self, value: str) -> None:
        self._chrome.message = value

    @property
    def selected(self) -> int:
        return self._grid.selected

    def update(self, world: World, delta_time: float) -> None:
        del world, delta_time
        before = self._grid.selected
        if self._input.is_action_pressed("move_left"):
            self._grid.move(-1, 0)
        if self._input.is_action_pressed("move_right"):
            self._grid.move(1, 0)
        if self._input.is_action_pressed("menu_up"):
            self._grid.move(0, -1)
        if self._input.is_action_pressed("menu_down"):
            self._grid.move(0, 1)
        if self._grid.selected != before:
            self._flow.play(audio_ids.MENU_MOVE, 0.5)
        if self._input.is_action_pressed("switch"):
            self._flow.toggle_duo()
        if self._input.is_action_pressed("jump"):
            self._flow.play(audio_ids.MENU_PICK, 0.7)
            self._flow.enter_level(self._grid.selected)
        elif self._input.is_action_pressed("echo") and self._flow.can_echo(self._grid.selected):
            self._flow.play(audio_ids.MENU_PICK, 0.7)
            self._flow.start_echo(self._grid.selected)
        elif self._input.is_action_pressed("quit"):
            self._flow.show_title()

    def render(self, world: World, renderer: IRenderer) -> None:
        del world
        self._chrome.draw(
            renderer, self._flow.duo,
            sum(1 for got in self._flow.shards if got), len(self._flow.shards),
            pads=self._flow.pads,
            echo=self._flow.can_echo(self._grid.selected),
        )
        self._grid.draw(renderer, self._flow.completed, self._flow.shards, self._flow.duo,
                        pads=self._flow.pads)


class PenumbraScene(IScene):
    """
    Simula enquanto a fase esta em andamento; congela quando ela termina.

    O congelamento e deliberado e nao e uma pausa generica: no instante em
    que Lumen se apaga ou os dois portais respondem, a ultima imagem do
    mundo continua na tela por baixo do painel. O jogador ve a causa da
    morte parada, em vez de um corte para um menu.
    """

    def __init__(
        self,
        flow: PenumbraFlow,
        runtime: LevelRuntime,
        state: DualityState,
        tuning: DualityTuning,
        input_provider: IInputProvider,
    ) -> None:
        self._flow = flow
        self._runtime = runtime
        self._state = state
        self._tuning = tuning
        self._input = input_provider
        self._gameplay = GameplayScene()
        self._frozen_seconds = 0.0
        self._echo_noted = False

    def on_enter(self, world: World, renderer: IRenderer) -> None:
        del world, renderer
        self._frozen_seconds = 0.0
        self._echo_noted = False

    def update(self, world: World, delta_time: float) -> None:
        if self._state.outcome != OUTCOME_PLAYING:
            self._update_frozen(delta_time)
            return

        if self._input.is_action_pressed("quit"):
            self._flow.show_pause()
            return

        world.step(delta_time)
        self._flow.record.frame(delta_time, self._state.active)

        # O segredo e concedido no instante em que acontece, e nao no fim da
        # fase: quem o encontrou parou de proposito e merece saber agora.
        if self._state.echo_found and not self._echo_noted:
            self._echo_noted = True
            self._flow.note_echo()

        if self._state.restart_requested:
            self._flow.note_failure()
            self._flow.record.restart()
            self._runtime.reset()
            return
        if self._state.outcome != OUTCOME_PLAYING:
            if self._state.outcome != OUTCOME_COMPLETE:
                self._flow.note_failure()
                self._flow.record.death()
            self._frozen_seconds = 0.0

    def render(self, world: World, renderer: IRenderer) -> None:
        self._flow.draw_world(world, renderer, self._gameplay)

    # ------------------------------------------------------------------

    def _update_frozen(self, delta_time: float) -> None:
        """Segura o resultado na tela por `flow.overlay_seconds`, ou ate o
        jogador confirmar -- o que vier primeiro. `overlay_min_seconds`
        existe pra que a tecla de pulo ainda pressionada no frame da morte
        nao dispense o aviso antes de ele ser lido."""
        flow = self._tuning.flow
        self._frozen_seconds += delta_time

        readable = self._frozen_seconds >= flow.overlay_min_seconds
        if readable and self._input.is_action_pressed("quit"):
            self._flow.show_menu()
            return

        dismissed = readable and any(
            self._input.is_action_pressed(action) for action in _DISMISS_ACTIONS
        )
        if not dismissed and self._frozen_seconds < flow.overlay_seconds:
            return

        if self._state.outcome == OUTCOME_COMPLETE:
            self._flow.finish_level(self._state.level_index)
        else:
            self._runtime.reset()
        self._frozen_seconds = 0.0


class InterludeScene(IScene):
    """
    A fala de um capitulo, entre duas fases. Nao chama `world.step()`.

    ESPAÇO mostra de uma vez as linhas que faltam; com tudo na tela, segue
    para a fase. ESC volta ao menu -- quem quer reler a fala volta a ela pela
    fase que a abre.
    """

    def __init__(self, flow: PenumbraFlow, input_provider: IInputProvider) -> None:
        self._flow = flow
        self._input = input_provider
        self._screen = InterludeScreen()
        self.interlude = None
        self.then_level = 0
        self.elapsed = 0.0

    def restart(self, interlude, then_level: int) -> None:
        self.interlude = interlude
        self.then_level = then_level
        self.elapsed = 0.0

    def update(self, world: World, delta_time: float) -> None:
        del world
        self.elapsed += delta_time
        if self._input.is_action_pressed("quit"):
            self._flow.show_menu()
            return
        if not any(self._input.is_action_pressed(a) for a in _DISMISS_ACTIONS):
            return
        if interlude_done(self.interlude, self.elapsed):
            self._flow.play(audio_ids.MENU_PICK, 0.6)
            self._flow.start_level(self.then_level)
        else:
            self.elapsed = len(self.interlude.lines) * INTERLUDE_LINE_SECONDS + 1.0

    def render(self, world: World, renderer: IRenderer) -> None:
        del world
        self._screen.draw(renderer, self.interlude, self.elapsed, pads=self._flow.pads)


class EchoScene(IScene):
    """
    O solo com eco: gravar a Lumen, rebobinar, jogar a Umbra ao lado dela.

    Irma da `PenumbraScene`, e nao um ramo dentro dela: o mundo aqui nao anda
    pelo `delta_time` do quadro, anda em ticks fixos pela `TapeSession` -- e
    misturar os dois relogios numa cena so seria o jeito mais facil de uma
    fita sair de sincronia sem motivo.

    As teclas sao as do solo, e cada uma tem UM sentido por momento:

    * **gravando** -- A/D, ESPACO e S comandam a Lumen; TAB rebobina; R
      recomeca a gravacao;
    * **jogando ao lado do eco** -- as mesmas teclas comandam a Umbra; TAB
      joga a fita fora e volta a gravar; R recomeca o presente;
    * **paradoxo** -- ESPACO ou R tentam o presente de novo; TAB regrava a
      Lumen a partir de um segundo antes do ponto marcado.
    """

    def __init__(
        self,
        flow: PenumbraFlow,
        tape,
        state: DualityState,
        tuning: DualityTuning,
        input_provider: IInputProvider,
    ) -> None:
        self._flow = flow
        self._tape = tape
        self._state = state
        self._tuning = tuning
        self._input = input_provider
        self._gameplay = GameplayScene()
        self._frozen_seconds = 0.0
        self._echo_noted = False

    def on_enter(self, world: World, renderer: IRenderer) -> None:
        del world, renderer
        self._frozen_seconds = 0.0
        self._echo_noted = False

    def update(self, world: World, delta_time: float) -> None:
        del world
        state, tape = self._state, self._tape
        if state.outcome != OUTCOME_PLAYING:
            self._update_frozen(delta_time)
            return

        if self._input.is_action_pressed("quit"):
            self._flow.show_pause()
            return
        if self._input.is_action_pressed("switch"):
            if tape.phase == TAPE_RECORD and not tape.replaying_prefix:
                tape.rewind()
                self._flow.play(audio_ids.ECHO, 0.6)
            elif tape.phase == TAPE_REPLAY:
                tape.rerecord()
                self._flow.play(audio_ids.MENU_MOVE, 0.6)
            return
        if self._input.is_action_pressed("restart"):
            self._flow.note_failure()
            self._flow.record.restart()
            tape.restart()
            return

        tape.advance(self._input, delta_time)
        self._flow.record.frame(delta_time)

        if state.echo_found and not self._echo_noted:
            self._echo_noted = True
            self._flow.note_echo()
        if state.outcome != OUTCOME_PLAYING:
            if state.outcome != OUTCOME_COMPLETE:
                self._flow.note_failure()
                self._flow.record.death()
            self._frozen_seconds = 0.0

    def render(self, world: World, renderer: IRenderer) -> None:
        self._flow.draw_world(world, renderer, self._gameplay)

    def _update_frozen(self, delta_time: float) -> None:
        """Vitoria e derrota comum se dispensam como na fase normal. O
        paradoxo, nao: ele espera a decisao -- tentar o presente de novo ou
        regravar o passado --, porque escolher por quem joga seria tirar dele
        justamente a parte que o modo existe para oferecer."""
        flow, state, tape = self._tuning.flow, self._state, self._tape
        self._frozen_seconds += delta_time
        readable = self._frozen_seconds >= flow.overlay_min_seconds
        if not readable:
            return
        if self._input.is_action_pressed("quit"):
            self._flow.show_menu()
            return

        if state.tape_paradox:
            if self._input.is_action_pressed("switch"):
                tape.rerecord_from_paradox()
                self._frozen_seconds = 0.0
            elif (self._input.is_action_pressed("jump")
                  or self._input.is_action_pressed("restart")):
                tape.retry_present()
                self._frozen_seconds = 0.0
            return

        dismissed = any(self._input.is_action_pressed(action) for action in _DISMISS_ACTIONS)
        if not dismissed and self._frozen_seconds < flow.overlay_seconds:
            return
        if state.outcome == OUTCOME_COMPLETE:
            self._flow.finish_level(state.level_index)
        else:
            tape.restart()
        self._frozen_seconds = 0.0
