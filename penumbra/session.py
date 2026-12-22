"""
Registro por fase: o que aconteceu em cada fase jogada, em `sessao.jsonl`.

Com as trinta fases abertas desde o inicio, a ordem em que elas aparecem no
menu e um palpite de quem as desenhou. O registro mede a ordem real: quantas
tentativas cada uma custou, quanto tempo, e do que se morreu nela. Um script
(`python -m tools.fases_dificeis`) le o arquivo e lista as mais dificeis.

O **mecanismo** -- buffer em memoria, gravar so no flush, nunca derrubar o
jogo, girar o arquivo grande -- e o `SessionLog` da engine. O que fica aqui e
o **formato** de Penumbra e QUANDO gravar:

* so em eventos (entrar na fase, morrer, reiniciar, sair dela) -- nunca por
  quadro. Por quadro so se somam dois floats e se compara um inteiro
  (`frame`), sem alocar nada;
* `flush` a cada fase que termina (vencida ou abandonada) e `close` ao sair.

O arquivo mora em `%APPDATA%/Penumbra/`, ao lado do progresso, e NUNCA na
pasta do executavel: ela pode ser somente-leitura, e quem joga nao deveria ter
um log aparecendo ao lado do `Penumbra.exe`.

Linhas que este modulo escreve (alem de `sessao_inicio`/`sessao_fim`, da
engine):

    fase_inicio  fase, numero, capitulo, modo
    morte        fase, causa, tentativa, tempo
    reinicio     fase, tentativa, tempo
    fase_fim     fase, numero, modo, resultado, tentativas, tempo, mortes{causa: n},
                 trocas, paradoxos, fps_min, fragmento

`tempo` e tempo de JOGO (soma dos quadros jogados; pausa e paineis nao
contam), em segundos.
"""
from __future__ import annotations

from ouroboros.bootstrap.save_file import default_save_path
from ouroboros.bootstrap.session_log import SessionLog

from penumbra.levels import LevelCatalog
from penumbra.state import DualityState

FILE_NAME = "sessao.jsonl"

MODE_SOLO = "solo"
MODE_DUO = "duo"
MODE_ECHO = "eco"

RESULT_WON = "vencida"
RESULT_LEFT = "abandonada"


def default_path():
    """`%APPDATA%/Penumbra/sessao.jsonl`: a mesma pasta do `progress.json`."""
    return default_save_path("Penumbra", FILE_NAME)


def open_log(version: str, path=None) -> SessionLog:
    return SessionLog(path if path is not None else default_path(), game_version=version)


class LevelRecord:
    """
    Conta uma fase de cada vez e escreve no `SessionLog` nas bordas.

    Sem log (`log=None`: testes, headless) conta do mesmo jeito e nao grava
    nada -- o resto do jogo nao sabe se o registro existe.
    """

    def __init__(self, log: SessionLog | None, catalog: LevelCatalog, state: DualityState) -> None:
        self.log = log
        self._catalog = catalog
        self._state = state
        self.open = False
        self.level_index = -1
        self.mode = MODE_SOLO
        self.attempts = 0
        self.play_seconds = 0.0
        self.attempt_seconds = 0.0
        self.switches = 0
        self.paradoxes = 0
        self.deaths: dict[str, int] = {}
        self.worst_frame = 0.0
        """O quadro mais longo da fase, em segundos. Vira `fps_min`."""
        self._last_active = 0
        self._skip_frame = True
        self._closed = False

    # ------------------------------------------------------------------
    # bordas
    # ------------------------------------------------------------------

    def begin(self, level_index: int, mode: str) -> None:
        """Entrou numa fase. Se havia outra aberta, ela foi abandonada."""
        self.leave()
        level = self._catalog.at(level_index)
        self.open = True
        self.level_index = int(level_index)
        self.mode = mode
        self.attempts = 1
        self.play_seconds = 0.0
        self.attempt_seconds = 0.0
        self.switches = 0
        self.paradoxes = 0
        self.deaths = {}
        self.worst_frame = 0.0
        self._new_attempt()
        if self.log is not None:
            self.log.event("fase_inicio", fase=level.level_id, numero=self.level_index + 1,
                           capitulo=level.chapter, modo=mode)

    def frame(self, delta_time: float, active: int = -1) -> None:
        """Um quadro JOGADO (a fase andou). `active` e o ser comandado, para
        contar as trocas; o eco passa -1 (la a troca e o laco, nao o TAB).

        O primeiro quadro de cada tentativa fica fora do FPS: ele carrega o
        tempo de montar a fase, e nao diz nada sobre o quadro do jogo."""
        if not self.open:
            return
        self.play_seconds += delta_time
        self.attempt_seconds += delta_time
        if self._skip_frame:
            self._skip_frame = False
        elif delta_time > self.worst_frame:
            self.worst_frame = delta_time
        if active >= 0:
            if active != self._last_active:
                self.switches += 1
            self._last_active = active

    def death(self) -> None:
        """A tentativa acabou em derrota (ou paradoxo). Le a causa do estado."""
        if not self.open:
            return
        cause = self._state.fail_cause or "outra"
        self.deaths[cause] = self.deaths.get(cause, 0) + 1
        if self._state.tape_paradox:
            self.paradoxes += 1
        if self.log is not None:
            level = self._catalog.at(self.level_index)
            self.log.event("morte", fase=level.level_id, causa=cause,
                           tentativa=self.attempts, tempo=round(self.attempt_seconds, 2))
        self.attempts += 1
        self._new_attempt()

    def restart(self) -> None:
        """`R`: a tentativa foi abandonada no meio. Conta como tentativa."""
        if not self.open:
            return
        if self.log is not None:
            level = self._catalog.at(self.level_index)
            self.log.event("reinicio", fase=level.level_id, tentativa=self.attempts,
                           tempo=round(self.attempt_seconds, 2))
        self.attempts += 1
        self._new_attempt()

    def finish(self, won: bool) -> None:
        """Fecha a fase aberta com o resultado e grava."""
        if not self.open:
            return
        self.open = False
        if self.log is None:
            return
        level = self._catalog.at(self.level_index)
        fps_min = round(1.0 / self.worst_frame, 1) if self.worst_frame > 0.0 else None
        self.log.event(
            "fase_fim", fase=level.level_id, numero=self.level_index + 1, modo=self.mode,
            resultado=RESULT_WON if won else RESULT_LEFT, tentativas=self.attempts,
            tempo=round(self.play_seconds, 2), mortes=dict(self.deaths),
            trocas=self.switches, paradoxos=self.paradoxes, fps_min=fps_min,
            fragmento=bool(won and self._state.shard_collected),
        )
        self.log.flush()

    def leave(self) -> None:
        """Saiu da fase sem vencer (menu, outra fase, fechar o jogo)."""
        self.finish(won=False)

    def close(self) -> None:
        """Fim da sessao. Pode ser chamado mais de uma vez (o fluxo ao sair
        pelo menu e o `atexit` ao fechar a janela): so o primeiro grava."""
        if self._closed:
            return
        self._closed = True
        self.leave()
        if self.log is not None:
            self.log.close()

    # ------------------------------------------------------------------

    def _new_attempt(self) -> None:
        # `LevelRuntime.reset` devolve o comando a Lumen: a volta nao e troca.
        self.attempt_seconds = 0.0
        self._last_active = 0
        self._skip_frame = True
