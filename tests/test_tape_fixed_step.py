"""
O eco sobre o `FixedStep` da engine (v0.7.0): o mesmo eco de antes.

A `TapeSession` tinha um acumulador proprio (tempo real -> ticks de 1/60 s,
no maximo quatro por quadro, o excesso descartado). Passou a usar o
`FixedStep` da engine, e a promessa e que nada mudou: os mesmos quadros
rodam os mesmos ticks, a mesma fita sai da gravacao e o mesmo mundo sai da
reproducao. O acumulador antigo fica copiado aqui (`_avancar_antigo`) como
referencia, e as duas versoes jogam a mesma sessao lado a lado, a 30, 60 e
144 Hz e num relogio de milissegundos com engasgos.

O hash e o recortado da engine (`world_state_hash(..., entities=)`): so a
Lumen, conferida a cada tick, mesmo com a Umbra andando no presente. O mundo
no fim e conferido pelo recorte por campo (`fields=`): a escala dos sprites e
da apresentacao (o `PresentationSystem` a anima e ela nao volta no reset de
uma passada), entao fica de fora; posicao e velocidade de todos entram.
"""
from __future__ import annotations

from itertools import cycle, islice

import numpy as np
import pytest
from ouroboros.bootstrap.replay import world_state_hash

from penumbra.state import LUMEN, OUTCOME_PLAYING, TAPE_RECORD, TAPE_REPLAY
from penumbra.tape import MAX_TICKS_PER_FRAME, TAPE_ACTIONS, TICK, TapeSession

LEVEL = "13_sob_o_vidro"
HASH_POOLS = ("transform", "velocity")
GAMEPLAY_FIELDS = {"transform": ("position_x", "position_y")}
"""Do `transform`, so a posicao; a `velocity` entra inteira."""
CAPACITY = 151
"""Um tick impar: a 30 Hz (dois ticks por quadro) a fita enche no MEIO de um
quadro e rebobina sozinha -- o caso em que o resto do quadro tem de morrer."""


def _hz(hz: float, seconds: float = 6.0) -> list[float]:
    return [1.0 / hz] * int(round(seconds * hz))


def _relogio_de_ms() -> list[float]:
    """O `clock.tick()` do pygame: milissegundos inteiros, um quadro lento
    (janela arrastada) e outro de cinco ticks, que o teto corta em quatro."""
    quadros = [ms / 1000.0 for ms in islice(cycle((16, 17, 17, 16, 18, 15)), 360)]
    quadros[40] = 0.3
    quadros[200] = 0.09
    return quadros


FRAME_SEQUENCES = {
    "30Hz": _hz(30),
    "60Hz": _hz(60),
    "144Hz": _hz(144),
    "ms_com_engasgos": _relogio_de_ms(),
}


def _avancar_antigo():
    """O `TapeSession.advance` de antes do `FixedStep`, copiado. O `_begin_*`
    dele zerava o acumulador; aqui, a troca de fase no meio do quadro (a fita
    encheu e rebobinou) faz o mesmo."""
    acc = [0.0]

    def avancar(tape: TapeSession, real_input, delta_time: float) -> int:
        acc[0] += delta_time
        ticks = 0
        while acc[0] >= TICK - 1e-9 and ticks < MAX_TICKS_PER_FRAME:
            acc[0] -= TICK
            if tape._state.outcome != OUTCOME_PLAYING:
                break
            fase = tape.phase
            tape.tick(tape.mask.encode(real_input))
            ticks += 1
            if tape.phase != fase:
                acc[0] = 0.0
            if not tape.active:
                break
        if ticks >= MAX_TICKS_PER_FRAME:
            acc[0] = 0.0
        return ticks

    return avancar


def _avancar_novo(tape: TapeSession, real_input, delta_time: float) -> int:
    return tape.advance(real_input, delta_time)


def _teclas(fase: int, t: float) -> set[str]:
    """O jogador, pelo relogio da passada: gravando, a Lumen anda e liga o
    facho; reproduzindo, a Umbra da uns passos para a direita."""
    if fase == TAPE_RECORD:
        teclas = {"move_right"} if 0.1 <= t < 2.0 else set()
        if 1.0 <= t < 1.05:
            teclas.add("ability")
        return teclas
    return {"move_right"} if 0.4 <= t < 1.2 else set()


def _level(simulation) -> int:
    for index in range(simulation.catalog.count):
        if simulation.catalog.at(index).level_id == LEVEL:
            return index
    raise AssertionError(f"fase {LEVEL!r} nao esta no catalogo")


def _tape(simulation) -> TapeSession:
    return TapeSession(simulation.world, simulation.state, simulation.runtime, simulation.tape.input,
                       capacity=CAPACITY, hash_pools=HASH_POOLS, hash_every=1, hash_lumen_only=True,
                       grids=(simulation.lumen_grid, simulation.umbra_grid))


def _sessao(simulation, input_provider, quadros, avancar) -> dict:
    """Grava a Lumen ate a fita encher, rebobina sozinha e reproduz com a
    Umbra andando -- tudo quadro a quadro, pelo `advance`."""
    tape = _tape(simulation)
    tape.start(_level(simulation))
    ticks, fase, t = [], tape.phase, 0.0
    for dt in quadros:
        if tape.phase != fase:
            fase, t = tape.phase, 0.0
        teclas = _teclas(fase, t)
        for action in TAPE_ACTIONS:
            input_provider.set_action_held(action, action in teclas)
        input_provider.poll()
        ticks.append(avancar(tape, input_provider, dt))
        t += dt
        if simulation.state.outcome != OUTCOME_PLAYING:
            break
    assert tape.tape is not None, "a fita nao encheu"
    return {
        "ticks": ticks,
        "bits": tape.tape.bits.tolist(),
        "hashes": tape.tape.hashes(),
        "trail": tape.trail[:tape.trail_count].copy(),
        "phase": tape.phase,
        "replay_tick": tape.replay_tick,
        "outcome": int(simulation.state.outcome),
        "paradox_tick": tape.paradox_tick,
        "desync_frame": tape.desync_frame,
        "world": world_state_hash(simulation.world, HASH_POOLS, fields=GAMEPLAY_FIELDS),
    }


@pytest.mark.parametrize("nome", list(FRAME_SEQUENCES))
def test_fixed_step_roda_o_mesmo_eco_que_o_acumulador_antigo(simulation, input_provider, nome):
    quadros = FRAME_SEQUENCES[nome]
    antes = _sessao(simulation, input_provider, quadros, _avancar_antigo())
    depois = _sessao(simulation, input_provider, quadros, _avancar_novo)

    assert depois["ticks"] == antes["ticks"], "algum quadro rodou outro numero de ticks"
    assert depois["bits"] == antes["bits"], "a fita gravada mudou"
    assert depois["hashes"] == antes["hashes"]
    assert np.array_equal(depois["trail"], antes["trail"])
    for chave in ("phase", "replay_tick", "outcome", "paradox_tick", "desync_frame", "world"):
        assert depois[chave] == antes[chave], chave

    # e o eco e um eco: a fita encheu, rebobinou e a reproducao andou ate o
    # fim dela sem paradoxo, com a Lumen bit a bit (o hash recortado)
    # enquanto a Umbra andava
    assert len(depois["bits"]) == CAPACITY
    assert depois["phase"] == TAPE_REPLAY
    assert depois["replay_tick"] >= CAPACITY - 1
    assert depois["paradox_tick"] == -1
    assert depois["desync_frame"] is None


def test_a_mesma_fita_da_o_mesmo_hash_a_30_60_e_144_hz(simulation, input_provider):
    """Grava uma vez (a 60 Hz) e reproduz a mesma fita a 30, 60 e 144 Hz pelo
    mesmo tempo real (3 s = 180 ticks): a Lumen confere tick a tick com a
    gravacao (o hash recortado) e o mundo termina igual nas tres, com a
    Umbra parada."""
    tape = _tape(simulation)
    tape.start(_level(simulation))
    t = 0.0
    while tape.phase == TAPE_RECORD:
        teclas = _teclas(TAPE_RECORD, t)
        for action in TAPE_ACTIONS:
            input_provider.set_action_held(action, action in teclas)
        input_provider.poll()
        tape.advance(input_provider, 1.0 / 60.0)
        t += 1.0 / 60.0
    for action in TAPE_ACTIONS:
        input_provider.set_action_held(action, False)
    input_provider.poll()

    finais = {}
    for hz in (30, 60, 144):
        tape.retry_present()
        ticks = 0
        for _ in range(3 * hz):
            ticks += tape.advance(input_provider, 1.0 / hz)
            assert simulation.state.outcome == OUTCOME_PLAYING, simulation.state.message
        assert ticks == 180, f"{hz} Hz rodou {ticks} ticks em 3 s"
        assert tape.replay_tick == 179
        assert tape.desync_frame is None, f"{hz} Hz: a Lumen divergiu no tick {tape.desync_frame}"
        lumen = int(simulation.state.entity_index[LUMEN])
        finais[hz] = (world_state_hash(simulation.world, HASH_POOLS, fields=GAMEPLAY_FIELDS),
                      world_state_hash(simulation.world, HASH_POOLS, entities=lumen))
    assert finais[30] == finais[60] == finais[144]
