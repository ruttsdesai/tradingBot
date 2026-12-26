"""
Python port of the structure engine in tradingview/rm_jadu_tona.pine.

Ports the indicator's MAIN LOGIC and ISS STATE MACHINE line for line, bar by
bar, with the default inputs: Show TJL / Show Levels on, Keep Only Last CHOCH
off, Stop On Tap on, Tap Source = wick, Zone Body % = 1.0, Max Live Levels =
140, ISS logic on, Stop ISS 3/4 on Wick Tap on. Drawing, labels, the MTF
dashboard and alerts are left out: they do not change which levels exist.

Pine semantics reproduced deliberately:
  * `na` compares false, so every comparison against an unset value is False.
  * Historical bars are always confirmed (barstate.isconfirmed / time_close <=
    timenow hold), which is what a backtest sees.
  * Order within a bar: tap-check existing levels -> running high/low -> CHOCH /
    BOS / retracement -> ISS machine (bull then bear, with both "invalidated"
    flags computed first) -> trim to 140 live levels -> compact.
  * Known quirks kept, not fixed: a dual CHOCH promotes the levels of the CHOCH
    whose QML is `lastQmlLeft` (an older one if the last CHOCH made no QML);
    promoted levels come back active even if already tapped.

Each Level carries `side` (+1 buy / -1 sell), derived from its label: the
indicator's own `dir` field is not the trade direction for every kind.
Events (CHOCH / BOS / ISS confirmations) are recorded with their bar index so the
same engine can supply the 1-minute entry trigger.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

NA = float("nan")
MAX_LIVE = 140
BODY_PCT = 1.0

KIND_NAME = {1: "TJL1", 2: "TJL2", 3: "SBR", 4: "RBS", 5: "DT", 6: "DB", 7: "QML", 8: "BEST",
             29: "ISS1", 30: "ISS3", 31: "ISS4", 32: "ISS3", 33: "ISS4", 34: "ISS2", 35: "ISS2"}
ISS_WICK = {30, 31, 32, 33, 34, 35}


def isna(x) -> bool:
    return x is None or (isinstance(x, float) and math.isnan(x))


def lt(a, b) -> bool:     # Pine `a < b` with na -> False
    return not isna(a) and not isna(b) and a < b


def gt(a, b) -> bool:
    return not isna(a) and not isna(b) and a > b


@dataclass
class Snap:
    bar: int = 0
    lvl: float = 0.0


@dataclass
class Level:
    left: int
    right: int
    top: float
    bot: float
    txt: str
    kind: int
    dir: int
    side: int
    active: bool = True
    deleted: bool = False
    stop_ready: bool = False
    stop_ready_bar: int = 0
    born: int = 0
    tf: str = ""
    end_reason: str = ""          # "tap" | "trim" | "deleted" | "promoted"
    windows: list = field(default_factory=list)   # [[start_bar, end_bar|None], ...] when usable

    def close_window(self, i: int) -> None:
        if self.windows and self.windows[-1][1] is None:
            self.windows[-1][1] = i

    @property
    def name(self) -> str:
        return self.txt

    @property
    def aplus(self) -> bool:
        return self.kind in (2, 7, 31, 33) or (self.kind == 8 and "QML" in self.txt)


@dataclass
class Event:
    bar: int
    kind: str      # CHOCH | BOS | ISS
    side: int      # +1 bullish, -1 bearish
    dual: bool = False


def level_dir(kind: int, is_high: bool) -> int:
    """f_levelDir, verbatim."""
    if kind in (1, 2):
        return 1 if is_high else -1
    if kind in (4, 6):
        return 1
    if kind in (3, 5):
        return -1
    if kind == 7:
        return -1 if is_high else 1
    if kind in (30, 31, 35):
        return 1
    if kind in (32, 33, 34):
        return -1
    return 0


def best_text(kind: int, d: int) -> str:
    """f_bestLevelText, verbatim."""
    return {3: "D-CHOCH SBR", 4: "D-CHOCH RBS", 5: "D-CHOCH DT", 6: "D-CHOCH DB"}.get(kind) or (
        "D-CHOCH SELL QML" if kind == 7 and d == 1 else
        "D-CHOCH BUY QML" if kind == 7 and d == -1 else "D-CHOCH QML")


class StructureEngine:
    def __init__(self, o, h, l, c, tf: str = ""):
        self.o, self.h, self.l, self.c = o, h, l, c
        self.tf = tf
        self.levels: list[Level] = []
        self.all_levels: list[Level] = []     # every level ever made, for analysis
        self.events: list[Event] = []
        self.trend = 0
        self.phase = 1
        self.runHigh = Snap(); self.runLow = Snap()
        self.lastCH = Snap(); self.lastCL = Snap()
        self.tjl1 = Snap(); self.tjl2 = Snap()
        self.runHighSet = self.runLowSet = self.lastCHSet = self.lastCLSet = self.tjl1Set = False
        self.lastChochSide = 0
        self.issOrTjlSinceChoch = False
        self.lastQmlLeft = None
        self._reset_bull_iss(0)
        self._reset_bear_iss(0)

    # ------------------------------------------------------------------ helpers
    def zone(self, b: int, is_high: bool):
        """f_candleZone on bar b."""
        o, c, h, l = self.o[b], self.c[b], self.h[b], self.l[b]
        body_top, body_bot = max(o, c), min(o, c)
        pad = max(body_top - body_bot, 0.0) * BODY_PCT * 0.01
        return (h, body_top - pad) if is_high else (body_bot + pad, l)

    def add_level(self, src: int, is_high: bool, txt: str, kind: int, born: int, side: int,
                  ready: bool = False) -> None:
        top, bot = self.zone(src, is_high)
        lv = Level(left=src, right=born, top=top, bot=bot, txt=txt, kind=kind,
                   dir=level_dir(kind, is_high), side=side, active=True, deleted=False,
                   stop_ready=ready, stop_ready_bar=born if ready else 0, born=born, tf=self.tf,
                   windows=[[born, None]])
        self.levels.append(lv)
        self.all_levels.append(lv)

    def _reset_bull_iss(self, state: int, i: int | None = None):
        self.bullIssState = state
        self.bullIssSecondBreakBar = None
        self.bullIssConfirmRunHigh = NA; self.bullIssConfirmRunHighBar = None
        self.bullIssBaseConfirmed = False
        if state == 1 and i is not None:
            self.bullIssBaseLow = self.l[i]; self.bullIssBaseLowBar = i
            self.bullIssRunHigh = self.h[i]; self.bullIssRunHighBar = i
        else:
            self.bullIssBaseLow = NA; self.bullIssBaseLowBar = None
            self.bullIssRunHigh = NA; self.bullIssRunHighBar = None
        self.bullIss1Level = NA; self.bullIss1Bar = None
        self.bullIss2Level = NA; self.bullIss2Bar = None
        self.bullABRunHigh = NA; self.bullABRunHighBar = None
        self.bullABRunLow = NA; self.bullABRunLowBar = None

    def _reset_bear_iss(self, state: int, i: int | None = None):
        self.bearIssState = state
        self.bearIssSecondBreakBar = None
        self.bearIssConfirmRunLow = NA; self.bearIssConfirmRunLowBar = None
        self.bearIssBaseConfirmed = False
        if state == 1 and i is not None:
            self.bearIssBaseHigh = self.h[i]; self.bearIssBaseHighBar = i
            self.bearIssRunLow = self.l[i]; self.bearIssRunLowBar = i
        else:
            self.bearIssBaseHigh = NA; self.bearIssBaseHighBar = None
            self.bearIssRunLow = NA; self.bearIssRunLowBar = None
        self.bearIss1Level = NA; self.bearIss1Bar = None
        self.bearIss2Level = NA; self.bearIss2Bar = None
        self.bearABRunLow = NA; self.bearABRunLowBar = None
        self.bearABRunHigh = NA; self.bearABRunHighBar = None

    # ------------------------------------------------------ level maintenance
    def update_levels(self, i: int) -> None:
        """f_updateLevels (tap = wick touch)."""
        h, l, c = self.h[i], self.l[i], self.c[i]
        for lv in self.levels:
            if lv.deleted or not lv.active:
                continue
            lv.right = i
            if lv.kind in ISS_WICK:
                if i > lv.born:
                    crossed = c > lv.top if lv.dir == 1 else c < lv.bot
                    if not lv.stop_ready and crossed:
                        lv.stop_ready = True
                        lv.stop_ready_bar = i
                    if lv.stop_ready and i > lv.stop_ready_bar and h >= lv.bot and l <= lv.top:
                        lv.active = False; lv.right = i; lv.end_reason = "tap"; lv.close_window(i)
            elif i > lv.born and h >= lv.bot and l <= lv.top:
                lv.active = False; lv.right = i; lv.end_reason = "tap"; lv.close_window(i)

    def delete_latest_tjl1(self, left: int, i: int) -> None:
        for lv in reversed(self.levels):
            if not lv.deleted and lv.active and lv.kind == 1 and lv.left == left:
                lv.deleted = True; lv.active = False; lv.end_reason = "deleted"; lv.close_window(i)
                break

    def promote(self, qml_left, i: int, new_side: int) -> None:
        """f_promoteLastChochLevelsToBest. `new_side` = direction of the dual CHOCH
        (course: the earlier levels convert to the new direction)."""
        if qml_left is None or not self.levels:
            return
        src_born = None
        for lv in reversed(self.levels):
            if lv.kind == 7 and not lv.deleted and lv.left == qml_left:
                src_born = lv.born
                break
        if src_born is None:
            return
        n = len(self.levels)
        for k in range(n - 1, -1, -1):
            src = self.levels[k]
            if 3 <= src.kind <= 7 and not src.deleted and src.born == src_born:
                btxt = best_text(src.kind, src.dir)
                src.deleted = True; src.active = False; src.end_reason = "promoted"; src.close_window(i)
                found = False
                for best in reversed(self.levels):
                    if (best.kind == 8 and not best.deleted and best.left == src.left and best.top == src.top
                            and best.bot == src.bot and best.txt == btxt):
                        best.active = True; best.right = i; best.born = i
                        best.stop_ready = False; best.stop_ready_bar = 0
                        best.side = new_side
                        best.windows.append([i, None])
                        found = True
                        break
                if not found:
                    nb = Level(left=src.left, right=i, top=src.top, bot=src.bot, txt=btxt, kind=8,
                               dir=src.dir, side=new_side, born=i, tf=self.tf, windows=[[i, None]])
                    self.levels.append(nb)
                    self.all_levels.append(nb)

    def trim(self, i: int) -> None:
        kept = 0
        for lv in reversed(self.levels):
            if lv.deleted:
                continue
            kept += 1
            if kept > MAX_LIVE:
                lv.deleted = True; lv.end_reason = lv.end_reason or "trim"; lv.close_window(i)

    # ----------------------------------------------------------------- one bar
    def step(self, i: int) -> None:
        if i < 2:
            return
        o, h, l, c = self.o, self.h, self.l, self.c
        self.update_levels(i)

        if not self.runHighSet or h[i] > self.runHigh.lvl:
            self.runHigh = Snap(i, h[i]); self.runHighSet = True
        if not self.runLowSet or l[i] < self.runLow.lvl:
            self.runLow = Snap(i, l[i]); self.runLowSet = True

        redP, greenP = c[i - 1] < o[i - 1], c[i - 1] > o[i - 1]
        redC, greenC = c[i] < o[i], c[i] > o[i]
        bearBaseShift = redC and c[i] < l[i - 1]
        bullBaseShift = greenC and c[i] > h[i - 1]
        bearShift = redP and redC and c[i] < l[i - 1]
        bullShift = greenP and greenC and c[i] > h[i - 1]
        bullRetr, bearRetr = bearShift, bullShift

        bearChoch = self.trend == 1 and self.lastCLSet and redP and c[i - 1] < self.lastCL.lvl and c[i] < self.lastCL.lvl
        bullChoch = self.trend == -1 and self.lastCHSet and greenP and c[i - 1] > self.lastCH.lvl and c[i] > self.lastCH.lvl

        if bearChoch:
            dual = self.lastChochSide == -1 and not self.issOrTjlSinceChoch
            self.events.append(Event(i, "CHOCH", -1, dual))
            if self.tjl1Set:
                self.delete_latest_tjl1(self.tjl1.bar, i)
            if dual:
                self.promote(self.lastQmlLeft, i, -1)
                self.add_level(self.runHigh.bar, True, "D-CHOCH DT", 5, i, -1)
            else:
                self.add_level(self.lastCL.bar, False, "SBR", 3, i, -1)
                if self.runHigh.bar != self.tjl1.bar:
                    self.add_level(self.runHigh.bar, True, "DT", 5, i, -1)
                if self.tjl1Set:
                    self.add_level(self.tjl1.bar, True, "SELL QML", 7, i, -1)
                    self.lastQmlLeft = self.tjl1.bar
            self.trend = -1; self.phase = 1
            self.lastCH = Snap(self.runHigh.bar, self.runHigh.lvl); self.lastCHSet = True
            self.runHigh = Snap(i, h[i]); self.runLow = Snap(i, l[i])
            self.lastChochSide = 1; self.issOrTjlSinceChoch = False
            self._reset_bull_iss(1, i)
            self._reset_bear_iss(0)

        elif bullChoch:
            dual = self.lastChochSide == 1 and not self.issOrTjlSinceChoch
            self.events.append(Event(i, "CHOCH", 1, dual))
            if self.tjl1Set:
                self.delete_latest_tjl1(self.tjl1.bar, i)
            if dual:
                self.promote(self.lastQmlLeft, i, 1)
                self.add_level(self.runLow.bar, False, "D-CHOCH DB", 6, i, 1)
            else:
                self.add_level(self.lastCH.bar, True, "RBS", 4, i, 1)
                if self.runLow.bar != self.tjl1.bar:
                    self.add_level(self.runLow.bar, False, "DB", 6, i, 1)
                if self.tjl1Set:
                    self.add_level(self.tjl1.bar, False, "BUY QML", 7, i, 1)
                    self.lastQmlLeft = self.tjl1.bar
            self.trend = 1; self.phase = 1
            self.lastCL = Snap(self.runLow.bar, self.runLow.lvl); self.lastCLSet = True
            self.runHigh = Snap(i, h[i]); self.runLow = Snap(i, l[i])
            self.lastChochSide = -1; self.issOrTjlSinceChoch = False
            self._reset_bear_iss(1, i)
            self._reset_bull_iss(0)

        else:
            if self.trend == 1 and self.phase == 2 and self.lastCHSet and c[i] > self.lastCH.lvl:
                self.events.append(Event(i, "BOS", 1))
                self.lastCL = Snap(self.runLow.bar, self.runLow.lvl); self.lastCLSet = True
                self.tjl1 = Snap(self.lastCH.bar, self.lastCH.lvl)
                self.tjl2 = Snap(self.lastCL.bar, self.lastCL.lvl)
                self.tjl1Set = True
                self.add_level(self.tjl1.bar, True, "BUY TJL1", 1, i, 1)
                self.add_level(self.tjl2.bar, False, "BUY TJL2", 2, i, 1)
                self.issOrTjlSinceChoch = True
                self.phase = 1
                self.runHigh = Snap(i, h[i]); self.runLow = Snap(i, l[i])
                self._reset_bear_iss(1, i)
                self._reset_bull_iss(0)
            elif self.trend == -1 and self.phase == 2 and self.lastCLSet and c[i] < self.lastCL.lvl:
                self.events.append(Event(i, "BOS", -1))
                self.lastCH = Snap(self.runHigh.bar, self.runHigh.lvl); self.lastCHSet = True
                self.tjl1 = Snap(self.lastCL.bar, self.lastCL.lvl)
                self.tjl2 = Snap(self.lastCH.bar, self.lastCH.lvl)
                self.tjl1Set = True
                self.add_level(self.tjl1.bar, False, "SELL TJL1", 1, i, -1)
                self.add_level(self.tjl2.bar, True, "SELL TJL2", 2, i, -1)
                self.issOrTjlSinceChoch = True
                self.phase = 1
                self.runHigh = Snap(i, h[i]); self.runLow = Snap(i, l[i])
                self._reset_bull_iss(1, i)
                self._reset_bear_iss(0)
            elif self.phase == 1:
                if self.trend != -1 and bullRetr:
                    self.lastCH = Snap(self.runHigh.bar, self.runHigh.lvl); self.lastCHSet = True
                    if not self.lastCLSet:
                        self.lastCL = Snap(self.runLow.bar, self.runLow.lvl); self.lastCLSet = True
                    self.trend = 1; self.phase = 2
                    self.runLow = Snap(i, l[i]) if l[i] < l[i - 1] else Snap(i - 1, l[i - 1])
                elif self.trend != 1 and bearRetr:
                    self.lastCL = Snap(self.runLow.bar, self.runLow.lvl); self.lastCLSet = True
                    if not self.lastCHSet:
                        self.lastCH = Snap(self.runHigh.bar, self.runHigh.lvl); self.lastCHSet = True
                    self.trend = -1; self.phase = 2
                    self.runHigh = Snap(i, h[i]) if h[i] > h[i - 1] else Snap(i - 1, h[i - 1])

        self._iss(i, bullBaseShift, bearBaseShift, bullShift, bearShift)
        self.trim(i)
        self.levels = [lv for lv in self.levels if not lv.deleted]

    # -------------------------------------------------------------- ISS machine
    def _iss(self, i, bullBaseShift, bearBaseShift, bullShift, bearShift) -> None:
        h, l, c = self.h, self.l, self.c
        bullInv = self.bullIssState >= 2 and not isna(self.bullIssBaseLow) and c[i] < self.bullIssBaseLow
        bearInv = self.bearIssState >= 2 and not isna(self.bearIssBaseHigh) and c[i] > self.bearIssBaseHigh

        # ---------------- bullish
        if bullInv:
            self._reset_bull_iss(1, i)
            self.bullIssBaseConfirmed = bullBaseShift
        elif self.bullIssState == 1:
            if isna(self.bullIssBaseLow) or l[i] < self.bullIssBaseLow:
                self.bullIssBaseLow = l[i]; self.bullIssBaseLowBar = i
                self.bullIssRunHigh = h[i]; self.bullIssRunHighBar = i
                self.bullIssBaseConfirmed = False
            if not self.bullIssBaseConfirmed:
                if bullBaseShift:
                    self.bullIssBaseConfirmed = True
                    self.bullIssRunHigh = h[i]; self.bullIssRunHighBar = i
            else:
                if isna(self.bullIssRunHigh) or h[i] > self.bullIssRunHigh:
                    self.bullIssRunHigh = h[i]; self.bullIssRunHighBar = i
                if bearShift and self.bullIssRunHighBar is not None and self.bullIssRunHighBar < i:
                    self.bullIss1Level = self.bullIssRunHigh; self.bullIss1Bar = self.bullIssRunHighBar
                    self.bullIssState = 2
                    self.bullIss2Level = l[i]; self.bullIss2Bar = i
        elif self.bullIssState == 2:
            if lt(l[i], self.bullIss2Level):
                self.bullIss2Level = l[i]; self.bullIss2Bar = i
            if gt(c[i], self.bullIss1Level):
                self.bullABRunHigh = h[i]; self.bullABRunHighBar = i
                self.bullABRunLow = l[i]; self.bullABRunLowBar = i
                self.bullIssState = 3
        elif self.bullIssState == 3:
            if lt(l[i], self.bullIss2Level):
                self.bullIss2Level = l[i]; self.bullIss2Bar = i
            if isna(self.bullABRunHigh) or h[i] > self.bullABRunHigh:
                self.bullABRunHigh = h[i]; self.bullABRunHighBar = i
                self.bullABRunLow = l[i]; self.bullABRunLowBar = i
            elif isna(self.bullABRunLow) or l[i] < self.bullABRunLow:
                self.bullABRunLow = l[i]; self.bullABRunLowBar = i
            if bearShift and self.bullABRunHighBar is not None and self.bullABRunLowBar is not None:
                self.bullIssState = 4
        elif self.bullIssState == 4:
            if isna(self.bullABRunLow) or l[i] < self.bullABRunLow:
                self.bullABRunLow = l[i]; self.bullABRunLowBar = i
            if lt(self.bullABRunLow, self.bullIss2Level):
                low_v, low_b = self.bullABRunLow, self.bullABRunLowBar
                self._reset_bull_iss(0)
                self.bullIssState = 1
                self.bullIssBaseLow = low_v; self.bullIssBaseLowBar = low_b
                self.bullIssRunHigh = h[i]; self.bullIssRunHighBar = i
            if (self.bullIssState == 4 and not isna(self.bullABRunHigh) and self.bullABRunLowBar is not None
                    and c[i] > self.bullABRunHigh):
                self.bullIssSecondBreakBar = i
                self.bullIssConfirmRunHigh = h[i]; self.bullIssConfirmRunHighBar = i
                self.bullIssState = 5
        elif self.bullIssState == 5:
            if isna(self.bullIssConfirmRunHigh) or h[i] > self.bullIssConfirmRunHigh:
                self.bullIssConfirmRunHigh = h[i]; self.bullIssConfirmRunHighBar = i
            if i > self.bullIssSecondBreakBar and bearShift:
                self.events.append(Event(i, "ISS", 1))
                self.add_level(self.bullIss1Bar, True, "ISS 1", 29, i, 1, ready=True)
                self.add_level(self.bullIss2Bar, False, "ISS 2", 34, i, 1, ready=True)
                self.add_level(self.bullABRunHighBar, True, "ISS 3", 30, i, 1, ready=True)
                self.add_level(self.bullABRunLowBar, False, "ISS 4", 31, i, 1, ready=True)
                self.trend = 1; self.phase = 2
                self.lastCH = Snap(self.bullIssConfirmRunHighBar, self.bullIssConfirmRunHigh)
                self.lastCL = Snap(self.bullABRunLowBar, self.bullABRunLow)
                self.lastCHSet = self.lastCLSet = True
                self.tjl1 = Snap(self.bullABRunHighBar, self.bullABRunHigh)
                self.tjl2 = Snap(self.bullABRunLowBar, self.bullABRunLow)
                self.tjl1Set = True
                self.runHigh = Snap(self.bullIssConfirmRunHighBar, self.bullIssConfirmRunHigh)
                self.runLow = Snap(i, l[i]) if l[i] < l[i - 1] else Snap(i - 1, l[i - 1])
                self.issOrTjlSinceChoch = True
                self._reset_bull_iss(0)
                self._reset_bear_iss(1, i)

        # ---------------- bearish (uses bearInv computed BEFORE the bull block)
        if bearInv:
            self._reset_bear_iss(1, i)
            self.bearIssBaseConfirmed = bearBaseShift
        elif self.bearIssState == 1:
            if isna(self.bearIssBaseHigh) or h[i] > self.bearIssBaseHigh:
                self.bearIssBaseHigh = h[i]; self.bearIssBaseHighBar = i
                self.bearIssRunLow = l[i]; self.bearIssRunLowBar = i
                self.bearIssBaseConfirmed = False
            if not self.bearIssBaseConfirmed:
                if bearBaseShift:
                    self.bearIssBaseConfirmed = True
                    self.bearIssRunLow = l[i]; self.bearIssRunLowBar = i
            else:
                if isna(self.bearIssRunLow) or l[i] < self.bearIssRunLow:
                    self.bearIssRunLow = l[i]; self.bearIssRunLowBar = i
                if bullShift and self.bearIssRunLowBar is not None and self.bearIssRunLowBar < i:
                    self.bearIss1Level = self.bearIssRunLow; self.bearIss1Bar = self.bearIssRunLowBar
                    self.bearIssState = 2
                    self.bearIss2Level = h[i]; self.bearIss2Bar = i
        elif self.bearIssState == 2:
            if gt(h[i], self.bearIss2Level):
                self.bearIss2Level = h[i]; self.bearIss2Bar = i
            if lt(c[i], self.bearIss1Level):
                self.bearABRunLow = l[i]; self.bearABRunLowBar = i
                self.bearABRunHigh = h[i]; self.bearABRunHighBar = i
                self.bearIssState = 3
        elif self.bearIssState == 3:
            if gt(h[i], self.bearIss2Level):
                self.bearIss2Level = h[i]; self.bearIss2Bar = i
            if isna(self.bearABRunLow) or l[i] < self.bearABRunLow:
                self.bearABRunLow = l[i]; self.bearABRunLowBar = i
                self.bearABRunHigh = h[i]; self.bearABRunHighBar = i
            elif isna(self.bearABRunHigh) or h[i] > self.bearABRunHigh:
                self.bearABRunHigh = h[i]; self.bearABRunHighBar = i
            if bullShift and self.bearABRunLowBar is not None and self.bearABRunHighBar is not None:
                self.bearIssState = 4
        elif self.bearIssState == 4:
            if isna(self.bearABRunHigh) or h[i] > self.bearABRunHigh:
                self.bearABRunHigh = h[i]; self.bearABRunHighBar = i
            if gt(self.bearABRunHigh, self.bearIss2Level):
                hi_v, hi_b = self.bearABRunHigh, self.bearABRunHighBar
                self._reset_bear_iss(0)
                self.bearIssState = 1
                self.bearIssBaseHigh = hi_v; self.bearIssBaseHighBar = hi_b
                self.bearIssRunLow = l[i]; self.bearIssRunLowBar = i
            if (self.bearIssState == 4 and not isna(self.bearABRunLow) and self.bearABRunHighBar is not None
                    and c[i] < self.bearABRunLow):
                self.bearIssSecondBreakBar = i
                self.bearIssConfirmRunLow = l[i]; self.bearIssConfirmRunLowBar = i
                self.bearIssState = 5
        elif self.bearIssState == 5:
            if isna(self.bearIssConfirmRunLow) or l[i] < self.bearIssConfirmRunLow:
                self.bearIssConfirmRunLow = l[i]; self.bearIssConfirmRunLowBar = i
            if i > self.bearIssSecondBreakBar and bullShift:
                self.events.append(Event(i, "ISS", -1))
                self.add_level(self.bearIss1Bar, False, "ISS 1", 29, i, -1, ready=True)
                self.add_level(self.bearIss2Bar, True, "ISS 2", 35, i, -1, ready=True)
                self.add_level(self.bearABRunLowBar, False, "ISS 3", 32, i, -1, ready=True)
                self.add_level(self.bearABRunHighBar, True, "ISS 4", 33, i, -1, ready=True)
                self.trend = -1; self.phase = 2
                self.lastCH = Snap(self.bearABRunHighBar, self.bearABRunHigh)
                self.lastCL = Snap(self.bearIssConfirmRunLowBar, self.bearIssConfirmRunLow)
                self.lastCHSet = self.lastCLSet = True
                self.tjl1 = Snap(self.bearABRunLowBar, self.bearABRunLow)
                self.tjl2 = Snap(self.bearABRunHighBar, self.bearABRunHigh)
                self.tjl1Set = True
                self.runHigh = Snap(i, h[i]) if h[i] > h[i - 1] else Snap(i - 1, h[i - 1])
                self.runLow = Snap(self.bearIssConfirmRunLowBar, self.bearIssConfirmRunLow)
                self.issOrTjlSinceChoch = True
                self._reset_bear_iss(0)
                self._reset_bull_iss(1, i)

    def run(self) -> "StructureEngine":
        for i in range(len(self.c)):
            self.step(i)
        return self


def run_engine(df, tf: str = "") -> StructureEngine:
    """Run the engine over a DataFrame with open/high/low/close columns."""
    return StructureEngine(df["open"].to_numpy(float), df["high"].to_numpy(float),
                           df["low"].to_numpy(float), df["close"].to_numpy(float), tf).run()
