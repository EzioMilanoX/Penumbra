"""
A borda da luz: o contorno entre eter aceso e apagado, e o pino no chao da
Lumen, tem de dizer EXATAMENTE o que a colisao diz.

Uma marca que mentisse seria pior que nenhuma -- o jogador confiaria nela.
Por isso o teste confere contra as grades de colisao do mesmo frame, nao
contra uma copia da regra.
"""
from __future__ import annotations

import numpy as np

from penumbra.light_edge import EDGE_COLOR, PIN_COLOR, LightEdges
from tests.conftest import advance, load_custom

_ROW = {
    9: "......*.....................",
    10: "..A.................B...X.Y.",
    11: "~~~~~~~~~~~~~~~~~~~~~~~~~~~~",
    12: ";;;;;;;;;;;;;;;;;;;;;;;;;;;;",
    13: "############################",
}
"""Uma fileira de eter com uma lampada numa ponta: aceso perto dela, apagado
longe -- e uma fileira de contra-eter embaixo, com a regra ao contrario."""


class _Rects:
    def __init__(self) -> None:
        self.rects = []

    def draw_ui_rect(self, x, y, w, h, rgba):
        self.rects.append((x, y, w, h, tuple(rgba)))


def _edges(simulation, input_provider) -> LightEdges:
    load_custom(simulation, _ROW)
    advance(simulation, input_provider, 2)
    edges = LightEdges(simulation.terrain, simulation.state)
    edges.update()
    return edges


def test_o_chao_da_lumen_e_o_da_grade_de_colisao(simulation, input_provider):
    edges = _edges(simulation, input_provider)
    terrain = simulation.terrain
    lumen = simulation.lumen_grid.cells.astype(bool)
    umbra = simulation.umbra_grid.cells.astype(bool)
    polar = terrain.ether | terrain.counter_ether
    assert np.array_equal(edges.lumen_floor, polar & lumen)
    assert np.array_equal(polar & ~edges.lumen_floor, polar & umbra)
    assert edges.lumen_floor[11].any() and not edges.lumen_floor[11].all(), (
        "o cenario precisa ter eter aceso E apagado na mesma fileira")


def test_o_contorno_fica_so_onde_o_dono_muda(simulation, input_provider):
    edges = _edges(simulation, input_provider)
    floor = edges.lumen_floor
    row = floor[11]
    changes = {col for col in range(len(row) - 1) if row[col] != row[col + 1]}
    assert {col for col in range(edges.vertical.shape[1]) if edges.vertical[11, col]} == changes
    # Eter sobre contra-eter: donos opostos em toda a coluna -- borda inteira.
    assert edges.horizontal[11].all()
    # Rocha nao tem dono: nada de contorno entre o contra-eter e a rocha.
    assert not edges.horizontal[12].any()


def test_desenha_um_pino_por_bloco_da_lumen_e_so_retangulos_opacos(simulation, input_provider):
    edges = _edges(simulation, input_provider)
    renderer = _Rects()
    edges.draw(renderer)
    pins = [r for r in renderer.rects if r[4] == PIN_COLOR]
    lines = [r for r in renderer.rects if r[4] == EDGE_COLOR]
    assert len(pins) == int(edges.lumen_floor.sum())
    assert len(lines) == int(edges.vertical.sum() + edges.horizontal.sum())
    assert all(r[4][3] == 255 for r in renderer.rects), (
        "alpha < 255 cria uma superficie por retangulo no backend pygame")


def test_a_alavanca_troca_o_dono_e_a_marca_acompanha(simulation, input_provider):
    edges = _edges(simulation, input_provider)
    before = edges.lumen_floor.copy()
    simulation.terrain.swap_polarity()
    advance(simulation, input_provider, 1)
    edges.update()
    polar = simulation.terrain.ether | simulation.terrain.counter_ether
    assert np.array_equal(edges.lumen_floor, polar & simulation.lumen_grid.cells.astype(bool))
    assert not np.array_equal(edges.lumen_floor, before)
