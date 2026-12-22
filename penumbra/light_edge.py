"""
A borda da luz: de quem e cada bloco de eter, dito alem do brilho.

O eter aceso e o apagado se distinguem por BRILHO, e so por ele -- e e
justamente perto da soleira (`solid_threshold`) que os dois lados ficam
parecidos: o aceso mais fraco e o apagado mais forte estao a poucos tons um do
outro. Num projetor lavado, num video comprimido ou para quem le pouco
contraste, a celula "parecia acesa" e a Lumen cai. Morrer assim e injusto.

Duas marcas, as duas fora do `World` (desenhadas pelo HUD, como os medidores):

* **o contorno** -- uma linha fina na fronteira entre dois blocos vizinhos de
  donos diferentes. E ali que o chao de um vira o do outro, e e ali que o
  jogador precisa olhar antes de pisar;
* **o pino** -- um ponto pequeno no meio de todo bloco que e chao da LUMEN
  (eter aceso, ou contra-eter apagado). O da Umbra fica liso. A diferenca
  vira presenca contra ausencia de forma, que nao depende de tom nenhum.

O dono e o mesmo que o `LightFieldSystem` grava nas grades de colisao (eter
aceso + contra-eter apagado = Lumen), lido do mesmo `state.lit` do mesmo
frame: a marca nunca diz uma coisa e a colisao outra.

Por quadro: as mascaras sao escritas em arrays alocados uma vez, e o desenho
so usa retangulos OPACOS (`draw_ui_rect` com alpha 255 vai direto ao
`pygame.draw.rect`, sem superficie temporaria).
"""
from __future__ import annotations

import numpy as np
from ouroboros.interfaces.renderer import IRenderer

from penumbra.state import DualityState
from penumbra.terrain import Terrain

EDGE_COLOR = (226, 230, 248, 255)
"""Branco frio, o da luz no ar: a linha e "aqui a luz acaba". Nao e dourado --
o dourado e reservado ao que exige os dois."""
PIN_COLOR = (88, 90, 122, 255)
"""Escuro o bastante para aparecer sobre o eter aceso mais claro, e da familia
do apagado: um pino de sombra no chao da luz."""

EDGE_WIDTH = 2.0
PIN_FRACTION = 0.16
"""Lado do pino, em fracao da celula (5 px numa celula de 32): visivel de
longe, pequeno demais para competir com os seres."""


class LightEdges:
    """Desenha o contorno e os pinos. Chamado pelo HUD, uma vez por quadro."""

    def __init__(self, terrain: Terrain, state: DualityState) -> None:
        self._terrain = terrain
        self._state = state
        shape = (terrain.rows, terrain.cols)
        self.lumen_floor = np.zeros(shape, dtype=bool)
        """Bloco polarizado que e chao da Lumen neste quadro."""
        self.polar = np.zeros(shape, dtype=bool)
        """Eter ou contra-eter: os unicos terrenos que trocam de dono."""
        self._dark = np.zeros(shape, dtype=bool)
        self._scratch = np.zeros(shape, dtype=bool)
        self.vertical = np.zeros((terrain.rows, terrain.cols - 1), dtype=bool)
        """Fronteira entre a coluna `c` e a `c + 1` da mesma linha."""
        self.horizontal = np.zeros((terrain.rows - 1, terrain.cols), dtype=bool)
        """Fronteira entre a linha `r` e a `r + 1` da mesma coluna."""
        self._h_scratch = np.zeros_like(self.horizontal)
        self._v_scratch = np.zeros_like(self.vertical)

    def update(self) -> None:
        """Recalcula as mascaras a partir do `state.lit` corrente. Le
        `terrain.ether`/`counter_ether` a cada chamada: a alavanca TROCA os
        dois arrays de lugar (`Terrain.swap_polarity`)."""
        terrain, state = self._terrain, self._state
        np.logical_not(state.lit, out=self._dark)
        np.logical_and(terrain.ether, state.lit, out=self.lumen_floor)
        np.logical_and(terrain.counter_ether, self._dark, out=self._scratch)
        np.logical_or(self.lumen_floor, self._scratch, out=self.lumen_floor)
        np.logical_or(terrain.ether, terrain.counter_ether, out=self.polar)

        floor, polar = self.lumen_floor, self.polar
        np.not_equal(floor[:, :-1], floor[:, 1:], out=self.vertical)
        np.logical_and(polar[:, :-1], polar[:, 1:], out=self._v_scratch)
        np.logical_and(self.vertical, self._v_scratch, out=self.vertical)
        np.not_equal(floor[:-1, :], floor[1:, :], out=self.horizontal)
        np.logical_and(polar[:-1, :], polar[1:, :], out=self._h_scratch)
        np.logical_and(self.horizontal, self._h_scratch, out=self.horizontal)

    def draw(self, renderer: IRenderer) -> None:
        self.update()
        size = self._terrain.cell_size
        half = EDGE_WIDTH / 2.0
        inset = size * 0.12
        span = size - 2.0 * inset

        vertical = self.vertical
        for row in range(vertical.shape[0]):
            if not vertical[row].any():
                continue
            for col in range(vertical.shape[1]):
                if vertical[row, col]:
                    renderer.draw_ui_rect((col + 1) * size - half, row * size + inset,
                                          EDGE_WIDTH, span, EDGE_COLOR)

        horizontal = self.horizontal
        for row in range(horizontal.shape[0]):
            if not horizontal[row].any():
                continue
            for col in range(horizontal.shape[1]):
                if horizontal[row, col]:
                    renderer.draw_ui_rect(col * size + inset, (row + 1) * size - half,
                                          span, EDGE_WIDTH, EDGE_COLOR)

        pin = max(2.0, round(size * PIN_FRACTION))
        offset = (size - pin) / 2.0
        floor = self.lumen_floor
        for row in range(floor.shape[0]):
            if not floor[row].any():
                continue
            for col in range(floor.shape[1]):
                if floor[row, col]:
                    renderer.draw_ui_rect(col * size + offset, row * size + offset,
                                          pin, pin, PIN_COLOR)
