"""
Registro por fase (`penumbra.session` sobre o `SessionLog` da engine).

O fluxo e as cenas de verdade, com o arquivo em `tmp_path` -- nunca o
`%APPDATA%` de quem roda os testes. O que se confere: uma linha por borda
(entrar, morrer, reiniciar, sair), a causa da morte em codigo estavel, o
`fase_fim` gravado no disco ja na saida da fase, e o script que ordena as
fases pela dificuldade medida.
"""
from __future__ import annotations

import tomllib
from pathlib import Path

import pytest
from ouroboros.bootstrap.session_log import SessionLog, read_session_log

from penumbra import __version__, session
from penumbra import progress as progress_module
from penumbra.state import (
    CAUSE_EXTINGUISHED,
    CAUSE_FELL,
    LUMEN,
    OUTCOME_FAILED,
    OUTCOME_PLAYING,
    UMBRA,
)
from tests.conftest import FRAME, advance, load_custom
from tools import fases_dificeis

_ROOT = Path(__file__).resolve().parents[1]


def _flow(simulation, input_provider, tmp_path, log):
    from penumbra.progress import Progress
    from penumbra.scenes import PenumbraFlow
    from penumbra.terrain import Terrain
    from tests.conftest import CELL_SIZE, GRID_COLS, GRID_ROWS
    from tests.test_shipped_levels import _FakeGameLoop

    return PenumbraFlow(
        _FakeGameLoop(), simulation.runtime, simulation.state,
        simulation.catalog, simulation.tuning, input_provider,
        preview_terrain=Terrain(GRID_COLS, GRID_ROWS, CELL_SIZE),
        progress=Progress(simulation.catalog.count, tmp_path / "progress.json"),
        tape=simulation.tape,
        session_log=log,
    )


def _frame(flow, simulation, input_provider, action: str | None = None) -> None:
    if action is not None:
        input_provider.set_action_held(action, True)
    input_provider.poll()
    flow._game_loop.current_scene.update(simulation.world, FRAME)
    if action is not None:
        input_provider.set_action_held(action, False)
        input_provider.poll()


def _drop_into_void(simulation, side: int) -> None:
    pool = simulation.world.get_pool("transform")
    row = pool.dense_row_of(int(simulation.state.entity_index[side]))
    terrain = simulation.terrain
    pool.active_view()["position_y"][row] = terrain.rows * terrain.cell_size + 10.0


def _kinds(path) -> list[str]:
    return [line["tipo"] for line in read_session_log(path)]


class TestRecordInTheFlow:
    def test_uma_fase_inteira_vira_linhas_no_arquivo(self, simulation, input_provider, tmp_path):
        path = tmp_path / "sessao.jsonl"
        flow = _flow(simulation, input_provider, tmp_path, SessionLog(path, game_version="teste"))
        flow.start_level(0)
        for _ in range(5):
            _frame(flow, simulation, input_provider)
        _frame(flow, simulation, input_provider, "switch")
        assert simulation.state.active == UMBRA

        _drop_into_void(simulation, LUMEN)
        _frame(flow, simulation, input_provider)
        assert simulation.state.outcome == OUTCOME_FAILED
        assert simulation.state.fail_cause == CAUSE_FELL
        simulation.runtime.reset()                       # o que o painel faz ao ser dispensado
        _frame(flow, simulation, input_provider, "restart")
        assert simulation.state.outcome == OUTCOME_PLAYING

        record = flow.record
        assert record.attempts == 3, "1 + uma morte + um reinicio"
        assert record.deaths == {CAUSE_FELL: 1}
        assert record.switches == 1, "a volta para a Lumen no reset nao e troca"
        assert _kinds(path) == [], "nada vai ao disco no meio da fase"

        flow.finish_level(0)
        lines = read_session_log(path)
        assert [line["tipo"] for line in lines] == [
            "sessao_inicio", "fase_inicio", "morte", "reinicio", "fase_fim"]
        start, death, restart, end = lines[1:]
        level_id = simulation.catalog.at(0).level_id
        assert start["fase"] == level_id and start["numero"] == 1 and start["modo"] == "solo"
        assert death["causa"] == CAUSE_FELL and death["tentativa"] == 1
        assert restart["tentativa"] == 2
        assert end["resultado"] == "vencida"
        assert end["tentativas"] == 3
        assert end["mortes"] == {CAUSE_FELL: 1}
        assert end["trocas"] == 1
        assert end["paradoxos"] == 0
        assert end["tempo"] > 0.0
        assert end["fps_min"] == pytest.approx(60.0, abs=0.5)

    def test_sair_pelo_menu_e_abandonar_e_grava(self, simulation, input_provider, tmp_path):
        path = tmp_path / "sessao.jsonl"
        flow = _flow(simulation, input_provider, tmp_path, SessionLog(path))
        flow.toggle_duo()
        flow.start_level(2)
        _frame(flow, simulation, input_provider)
        flow.show_menu()
        end = read_session_log(path)[-1]
        assert end["tipo"] == "fase_fim"
        assert end["resultado"] == "abandonada" and end["modo"] == "duo" and end["numero"] == 3

    def test_trocar_de_fase_fecha_a_anterior(self, simulation, input_provider, tmp_path):
        path = tmp_path / "sessao.jsonl"
        flow = _flow(simulation, input_provider, tmp_path, SessionLog(path))
        flow.start_level(0)
        flow.start_level(1)
        assert _kinds(path)[-1] == "fase_fim"
        assert flow.record.open and flow.record.level_index == 1

    def test_sair_do_jogo_fecha_a_sessao_uma_vez_so(self, simulation, input_provider, tmp_path):
        path = tmp_path / "sessao.jsonl"
        flow = _flow(simulation, input_provider, tmp_path, SessionLog(path))
        flow.start_level(0)
        flow.quit()
        flow.record.close()                              # o atexit, depois
        kinds = _kinds(path)
        assert kinds[-2:] == ["fase_fim", "sessao_fim"]
        assert kinds.count("sessao_fim") == 1

    def test_o_eco_conta_o_paradoxo(self, simulation, input_provider, tmp_path):
        from tests.test_tape_echo import _BRIDGE, ABILITY, TestParadox, _play

        path = tmp_path / "sessao.jsonl"
        flow = _flow(simulation, input_provider, tmp_path, SessionLog(path))
        flow.start_echo(_index(simulation, "13_sob_o_vidro"))
        load_custom(simulation, _BRIDGE)
        TestParadox()._record_crossing(simulation)
        _play(simulation, lambda tick: ABILITY if tick == 0 else 0)
        assert simulation.state.tape_paradox
        flow.record.death()                              # o que a cena do eco faz ao ver a derrota
        assert flow.record.paradoxes == 1
        assert flow.record.deaths == {"paradoxo": 1}
        flow.show_menu()
        end = read_session_log(path)[-1]
        assert end["modo"] == "eco" and end["paradoxos"] == 1

    def test_sem_log_conta_e_nao_grava(self, simulation, input_provider, tmp_path):
        flow = _flow(simulation, input_provider, tmp_path, None)
        flow.start_level(0)
        _frame(flow, simulation, input_provider, "restart")
        flow.show_menu()
        flow.quit()
        assert flow.record.attempts == 2
        assert list(tmp_path.glob("*.jsonl")) == []


def _index(simulation, level_id: str) -> int:
    for index in range(simulation.catalog.count):
        if simulation.catalog.at(index).level_id == level_id:
            return index
    raise AssertionError(level_id)


def test_apagar_no_escuro_tem_causa_propria(simulation, input_provider):
    load_custom(simulation, {
        10: "....A...B...........X....Y..",
        11: "############################",
    })
    for _ in range(600):
        advance(simulation, input_provider)
        if simulation.state.outcome != OUTCOME_PLAYING:
            break
    assert simulation.state.fail_cause == CAUSE_EXTINGUISHED, simulation.state.message


def test_o_registro_mora_ao_lado_do_save():
    """Nunca na pasta do executavel: a mesma pasta do `progress.json`."""
    assert session.default_path().parent == progress_module.default_path().parent
    assert session.default_path().name == "sessao.jsonl"


def test_a_versao_do_jogo_bate_com_o_pyproject():
    with open(_ROOT / "pyproject.toml", "rb") as handle:
        assert __version__ == tomllib.load(handle)["project"]["version"]


class TestHardestLevels:
    def _end(self, fase, numero, tentativas, tempo=10.0, modo="solo", **extra):
        return {"tipo": "fase_fim", "fase": fase, "numero": numero, "modo": modo,
                "resultado": "vencida", "tentativas": tentativas, "tempo": tempo, **extra}

    def test_ordena_por_tentativas_por_vez(self):
        events = [
            self._end("01_a", 1, 1),
            self._end("05_b", 5, 6, mortes={"apagou": 4, "caiu": 1}),
            self._end("05_b", 5, 2, mortes={"apagou": 1}),
            self._end("09_c", 9, 3),
            {"tipo": "morte", "fase": "01_a"},
            self._end("09_c", 9, 30, modo="duo"),
        ]
        rows = fases_dificeis.summarize(events, "solo")
        assert [row.fase for row in rows] == ["05_b", "09_c", "01_a"]
        assert rows[0].tentativas_media == pytest.approx(4.0)
        assert rows[0].causa_principal == "apagou (5)"
        assert fases_dificeis.summarize(events, "duo")[0].fase == "09_c"

    def test_le_o_arquivo_girado_e_imprime(self, tmp_path, capsys):
        path = tmp_path / "sessao.jsonl"
        old = SessionLog(tmp_path / "sessao.1.jsonl")
        old.event("fase_fim", **{k: v for k, v in self._end("02_x", 2, 4).items() if k != "tipo"})
        old.close()
        log = SessionLog(path)
        log.event("fase_fim", **{k: v for k, v in self._end("03_y", 3, 1).items() if k != "tipo"})
        log.close()
        assert {row.fase for row in fases_dificeis.summarize(fases_dificeis.read_events(path))} == {
            "02_x", "03_y"}
        assert fases_dificeis.main([str(path)]) == 0
        out = capsys.readouterr().out
        assert out.index("02_x") < out.index("03_y")

    def test_arquivo_vazio_avisa(self, tmp_path, capsys):
        assert fases_dificeis.main([str(tmp_path / "nada.jsonl")]) == 1
        assert "nenhuma fase" in capsys.readouterr().out
