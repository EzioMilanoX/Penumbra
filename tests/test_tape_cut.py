"""
Regravar "a partir do paradoxo" com o corte da engine (`Replay.truncated`): o
mesmo prefixo e o mesmo eco de antes.

A `TapeSession` cortava a fita a mao (um `Replay` novo com as fatias de
`bits`/`dts`). Passou a usar o `Replay.truncated` da engine. O corte antigo
fica copiado aqui (`_cortar_antigo`) como referencia: o prefixo sai igual em
todo ponto de corte (inclusive antes do comeco e depois do fim da fita), e a
regravacao inteira -- o passado que se repete, a Lumen de volta ao jogador,
rebobinar e reproduzir -- da a mesma fita, os mesmos hashes e a mesma
trajetoria.

O prefixo novo traz a mais o que o `truncated` preserva da fita (o `meta`
com a fase e os hashes de antes do corte). O jogo so le `bits` e
`frame_count` do prefixo -- a gravacao nova re-registra o trecho tick a tick
--, entao isso nao chega ao eco; `_prefixo` compara o que o jogo le.
"""
from __future__ import annotations

import numpy as np
from ouroboros.bootstrap.replay import Replay

from penumbra.state import LUMEN, OUTCOME_PLAYING, TAPE_RECORD
from penumbra.tape import REWIND_MARGIN_TICKS, TAPE_ACTIONS, TAPE_VERSION, TapeSession
from tests.conftest import load_custom, position
from tests.test_tape_echo import _BRIDGE

LEFT, RIGHT, JUMP, ABILITY = 1, 2, 4, 8


def _cortar_antigo(tape: TapeSession) -> None:
    """O `rerecord_from_paradox` de antes do `Replay.truncated`, copiado."""
    if tape.tape is None:
        tape.rerecord()
        return
    cut = max(0, min(tape.tape.frame_count, tape.paradox_tick - REWIND_MARGIN_TICKS))
    tape._prefix = Replay(TAPE_ACTIONS, tape.tape.bits[:cut], tape.tape.dts[:cut],
                          game_version=TAPE_VERSION) if cut > 0 else None
    tape._begin_record()


def _cortar_novo(tape: TapeSession) -> None:
    tape.rerecord_from_paradox()


def _tape(simulation) -> TapeSession:
    return TapeSession(simulation.world, simulation.state, simulation.runtime, simulation.tape.input,
                       hash_pools=("transform", "velocity"), hash_every=1, hash_lumen_only=True,
                       grids=(simulation.lumen_grid, simulation.umbra_grid))


def _goal_x(simulation) -> float:
    return 20.5 * simulation.terrain.cell_size


def _gravar_travessia(simulation, tape: TapeSession, wait_ticks: int) -> None:
    """A Lumen espera `wait_ticks` e atravessa a ponte; a fita rebobina."""
    goal_x = _goal_x(simulation)
    for tick in range(400):
        x = position(simulation, LUMEN)[0]
        tape.tick(RIGHT if tick >= wait_ticks and x < goal_x - 2 else 0)
        assert simulation.state.outcome == OUTCOME_PLAYING, simulation.state.message
        if abs(position(simulation, LUMEN)[0] - goal_x) <= 2:
            break
    tape.rewind()


def _paradoxo(simulation, tape: TapeSession) -> int:
    """A Umbra engole a lampada da ponte no tick zero: o eco cai."""
    for tick in range(400):
        tape.tick(ABILITY if tick == 0 else 0)
        if simulation.state.outcome != OUTCOME_PLAYING:
            break
    assert simulation.state.tape_paradox, simulation.state.message
    return tape.paradox_tick


def _prefixo(tape: TapeSession):
    """O que o jogo le do prefixo (e o que o define como fita)."""
    p = tape._prefix
    if p is None:
        return None
    return (p.actions, p.bits.tolist(), p.dts.tolist(), p.game_version, p.seed, p.start_frame)


def test_o_prefixo_e_o_mesmo_em_todo_ponto_de_corte(simulation):
    load_custom(simulation, _BRIDGE)
    tape = _tape(simulation)
    tape.start()
    _gravar_travessia(simulation, tape, wait_ticks=120)
    n = tape.tape.frame_count
    assert n > REWIND_MARGIN_TICKS + 2
    cortes = (-1, 0, 1, REWIND_MARGIN_TICKS - 1, REWIND_MARGIN_TICKS, REWIND_MARGIN_TICKS + 1,
              REWIND_MARGIN_TICKS + 2, n // 2, n + REWIND_MARGIN_TICKS - 1, n + REWIND_MARGIN_TICKS,
              n + 500)
    for paradox_tick in cortes:
        prefixos = []
        for cortar in (_cortar_antigo, _cortar_novo):
            tape.paradox_tick = paradox_tick
            cortar(tape)
            prefixos.append((_prefixo(tape), tape.prefix_ticks, tape.replaying_prefix))
        assert prefixos[1] == prefixos[0], f"paradoxo no tick {paradox_tick}"


def _sessao(simulation, cortar) -> dict:
    """Grava, sofre o paradoxo, regrava dali (o jogador aperta outra coisa
    enquanto o passado se repete, e depois atravessa de novo), rebobina e
    reproduz com a Umbra parada."""
    load_custom(simulation, _BRIDGE)
    tape = _tape(simulation)
    tape.start()
    _gravar_travessia(simulation, tape, wait_ticks=120)
    original = tape.tape.bits.tolist()
    paradox_tick = _paradoxo(simulation, tape)

    cortar(tape)
    assert simulation.state.tape_phase == TAPE_RECORD
    prefixo = tape.prefix_ticks
    goal_x = _goal_x(simulation)
    for _ in range(600):
        x = position(simulation, LUMEN)[0]
        tape.tick(LEFT | JUMP if tape.replaying_prefix else (RIGHT if x < goal_x - 2 else 0))
        assert simulation.state.outcome == OUTCOME_PLAYING, simulation.state.message
        if not tape.replaying_prefix and abs(position(simulation, LUMEN)[0] - goal_x) <= 2:
            break
    tape.rewind()
    for _ in range(tape.trail_count):
        tape.tick(0)
    return {
        "original": original,
        "paradox_tick": paradox_tick,
        "prefix_ticks": prefixo,
        "bits": tape.tape.bits.tolist(),
        "dts": tape.tape.dts.tolist(),
        "hashes": tape.tape.hashes(),
        "meta": tape.tape.meta,
        "seed": tape.tape.seed,
        "trail": tape.trail[:tape.trail_count].copy(),
        "outcome": int(simulation.state.outcome),
        "paradox_after": tape.paradox_tick,
        "desync_frame": tape.desync_frame,
    }


def test_regravar_desde_o_paradoxo_da_o_mesmo_eco_que_o_corte_antigo(simulation):
    antes = _sessao(simulation, _cortar_antigo)
    depois = _sessao(simulation, _cortar_novo)

    assert antes["prefix_ticks"] == antes["paradox_tick"] - REWIND_MARGIN_TICKS > 0
    for chave in ("original", "paradox_tick", "prefix_ticks", "bits", "dts", "hashes", "meta", "seed",
                  "outcome", "paradox_after", "desync_frame"):
        assert depois[chave] == antes[chave], chave
    assert np.array_equal(depois["trail"], antes["trail"])

    # e a regravacao e um eco: o passado repetido e a fita antiga (as
    # teclas do jogador ignoradas), e a fita nova se reproduz sem paradoxo
    # nem divergencia
    k = depois["prefix_ticks"]
    assert depois["bits"][:k] == depois["original"][:k]
    assert depois["bits"] != depois["original"]
    assert depois["paradox_after"] == -1
    assert depois["desync_frame"] is None
