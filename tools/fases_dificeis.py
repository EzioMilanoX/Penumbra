"""
As fases mais dificeis, medidas pelo registro por fase.

    python -m tools.fases_dificeis                 # le %APPDATA%/Penumbra/sessao.jsonl
    python -m tools.fases_dificeis caminho.jsonl   # outro arquivo (de outra pessoa, p.ex.)
    python -m tools.fases_dificeis --modo duo      # so um modo: solo, duo ou eco

Le as linhas `fase_fim` (`penumbra.session`) -- tambem do arquivo girado
`sessao.1.jsonl`, se houver -- e ordena as fases por tentativas medias por
vez jogada. Abandonar conta: uma fase largada no meio custou as tentativas que
custou. A ordem do menu e um palpite; esta e a medida.
"""
from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass, field
from pathlib import Path

from ouroboros.bootstrap.session_log import read_session_log

from penumbra.session import RESULT_WON, default_path


@dataclass
class LevelStats:
    fase: str
    numero: int
    vezes: int = 0
    vencidas: int = 0
    tentativas: int = 0
    tempo: float = 0.0
    paradoxos: int = 0
    trocas: int = 0
    mortes: dict[str, int] = field(default_factory=dict)
    fps_min: float | None = None

    @property
    def tentativas_media(self) -> float:
        return self.tentativas / self.vezes if self.vezes else 0.0

    @property
    def tempo_medio(self) -> float:
        return self.tempo / self.vezes if self.vezes else 0.0

    @property
    def causa_principal(self) -> str:
        if not self.mortes:
            return "-"
        cause, count = max(self.mortes.items(), key=lambda item: (item[1], item[0]))
        return f"{cause} ({count})"


def read_events(path: Path) -> list[dict]:
    """O arquivo e, antes dele, o girado (`sessao.1.jsonl`): o mais antigo primeiro."""
    rotated = path.with_name(path.stem + ".1" + path.suffix)
    return read_session_log(rotated) + read_session_log(path)


def summarize(events, mode: str | None = None) -> list[LevelStats]:
    """Uma linha por fase, da mais dificil para a mais facil."""
    stats: dict[str, LevelStats] = {}
    for event in events:
        if event.get("tipo") != "fase_fim":
            continue
        if mode is not None and event.get("modo") != mode:
            continue
        fase = str(event.get("fase", "?"))
        entry = stats.setdefault(fase, LevelStats(fase, int(event.get("numero", 0) or 0)))
        entry.vezes += 1
        entry.vencidas += 1 if event.get("resultado") == RESULT_WON else 0
        entry.tentativas += int(event.get("tentativas", 0) or 0)
        entry.tempo += float(event.get("tempo", 0.0) or 0.0)
        entry.paradoxos += int(event.get("paradoxos", 0) or 0)
        entry.trocas += int(event.get("trocas", 0) or 0)
        for cause, count in (event.get("mortes") or {}).items():
            entry.mortes[cause] = entry.mortes.get(cause, 0) + int(count)
        fps = event.get("fps_min")
        if isinstance(fps, (int, float)):
            entry.fps_min = fps if entry.fps_min is None else min(entry.fps_min, fps)
    return sorted(stats.values(),
                  key=lambda s: (-s.tentativas_media, -s.tempo_medio, s.numero))


def render_table(rows: list[LevelStats]) -> str:
    header = (f"{'#':>3}  {'fase':<28} {'vezes':>5} {'venc.':>5} {'tent./vez':>9} "
              f"{'tempo/vez':>9} {'parad.':>6} {'fps min':>7}  morte mais comum")
    lines = [header, "-" * len(header)]
    for s in rows:
        fps = f"{s.fps_min:.0f}" if s.fps_min is not None else "-"
        lines.append(
            f"{s.numero:>3}  {s.fase[:28]:<28} {s.vezes:>5} {s.vencidas:>5} {s.tentativas_media:>9.1f} "
            f"{s.tempo_medio:>8.0f}s {s.paradoxos:>6} {fps:>7}  {s.causa_principal}"
        )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="As fases mais dificeis, pelo registro por fase.")
    parser.add_argument("arquivo", nargs="?", help="sessao.jsonl (padrao: o do save do jogo)")
    parser.add_argument("--modo", choices=("solo", "duo", "eco"), help="so um modo")
    parser.add_argument("--top", type=int, default=0, help="so as N primeiras")
    args = parser.parse_args(argv)

    path = Path(args.arquivo) if args.arquivo else default_path()
    rows = summarize(read_events(path), args.modo)
    if not rows:
        print(f"nenhuma fase registrada em {path}")
        return 1
    if args.top > 0:
        rows = rows[:args.top]
    print(render_table(rows))
    return 0


if __name__ == "__main__":
    sys.exit(main())
