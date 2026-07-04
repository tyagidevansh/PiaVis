"""
keyboard.py — 61-key piano keyboard widget for pygame.
Range: C2 (MIDI 36) to C7 (MIDI 96).
Supports dynamic resize (call resize() before draw()).
"""
import math
import pygame
from typing import Dict, List, Optional, Tuple

MIDI_MIN = 36
MIDI_MAX = 96
NOTE_NAMES = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B']

_SEMI_WHITE = {0: 0, 2: 1, 4: 2, 5: 3, 7: 4, 9: 5, 11: 6}
_SEMI_BLACK = {1: 0.5, 3: 1.5, 6: 3.5, 8: 4.5, 10: 5.5}
_BLACK_SET  = frozenset(_SEMI_BLACK)
_WHITE_SET  = frozenset(_SEMI_WHITE)

_WK_BASE   = (232, 228, 218)
_WK_ACTIVE = (255, 205, 45)
_WK_BORDER = (86, 84, 98)
_BK_BASE   = (22, 22, 30)
_BK_ACTIVE = (35, 215, 215)
_BK_BORDER = (52, 52, 66)
_BK_HILITE = (42, 42, 58)
_GLOW_WK   = (255, 180, 20)
_GLOW_BK   = (0, 200, 205)


def is_black(midi: int) -> bool:
    return (midi % 12) in _BLACK_SET


def _lerp(c1, c2, t):
    t = max(0.0, min(1.0, t))
    return tuple(int(c1[i] + (c2[i] - c1[i]) * t) for i in range(3))


class PianoKeyboard:
    def __init__(self):
        self._white_midis = [m for m in range(MIDI_MIN, MIDI_MAX + 1) if not is_black(m)]
        self.n_white = len(self._white_midis)
        self._rects: Dict[int, Tuple[pygame.Rect, bool]] = {}
        self.brightness: Dict[int, float] = {}
        self._last_seen: Dict[int, float] = {}
        self._ripples: List[list] = []
        self._prev_active: Optional[int] = None
        self._layout: Optional[tuple] = None
        self.x = self.y = 0
        self.width = self.white_h = self.black_h = 1
        self.wkw = self.bkw = 1.0

    def resize(self, x: int, y: int, width: int,
               white_h: int, black_h: int) -> None:
        new = (x, y, width, white_h, black_h)
        if new == self._layout:
            return
        self._layout = new
        self.x, self.y = x, y
        self.width, self.white_h, self.black_h = width, white_h, black_h
        self.wkw = width / self.n_white
        self.bkw = self.wkw * 0.62
        self._build_rects()
        self._ripples.clear()

    def _build_rects(self):
        self._rects.clear()
        for midi in range(MIDI_MIN, MIDI_MAX + 1):
            oct_idx  = (midi - MIDI_MIN) // 12
            semitone = midi % 12
            if semitone in _WHITE_SET:
                col = oct_idx * 7 + _SEMI_WHITE[semitone]
                rx  = self.x + col * self.wkw
                self._rects[midi] = (
                    pygame.Rect(int(rx), self.y, max(1, int(self.wkw) - 1), self.white_h),
                    False,
                )
            else:
                col = oct_idx * 7 + _SEMI_BLACK[semitone]
                rx  = self.x + col * self.wkw - self.bkw / 2
                self._rects[midi] = (
                    pygame.Rect(int(rx), self.y, max(1, int(self.bkw)), self.black_h),
                    True,
                )

    def key_rect(self, midi: int) -> Optional[pygame.Rect]:
        """Return the rect for a MIDI note, or None if out of range."""
        entry = self._rects.get(midi)
        return entry[0] if entry else None

    def update(self, active_midi: Optional[int], now: float,
               hold: float = 0.18, decay: float = 2.0) -> None:
        if active_midi is not None:
            self.brightness[active_midi] = 1.0
            self._last_seen[active_midi] = now
            if active_midi != self._prev_active:
                entry = self._rects.get(active_midi)
                if entry:
                    rect, blk = entry
                    mid_y = self.y + (self.black_h if blk else self.white_h) // 2
                    clr   = _BK_ACTIVE if blk else _WK_ACTIVE
                    self._ripples.append([rect.centerx, mid_y, 0.0, 85.0, now, clr])
        self._prev_active = active_midi

        for midi in list(self._last_seen):
            if midi == active_midi:
                continue
            elapsed = now - self._last_seen[midi]
            if elapsed < hold:
                self.brightness[midi] = 1.0
            elif elapsed < hold + decay:
                self.brightness[midi] = (1.0 - (elapsed - hold) / decay) ** 2
            else:
                self.brightness.pop(midi, None)
                self._last_seen.pop(midi, None)

    @staticmethod
    def _glow(surf, rect, color, brightness):
        for expand, af in ((20, 0.18), (11, 0.32), (5, 0.52)):
            a = int(brightness * af * 255)
            if a < 2:
                continue
            gr = rect.inflate(expand * 2, expand * 2)
            gs = pygame.Surface((gr.width, gr.height), pygame.SRCALPHA)
            pygame.draw.rect(gs, (*color, a), (0, 0, gr.width, gr.height), border_radius=6)
            surf.blit(gs, gr.topleft)

    def _draw_ripples(self, surf, now):
        dead = []
        for rip in self._ripples:
            cx, cy, _, max_r, born, color = rip
            t = (now - born) / 0.70
            if t >= 1.0:
                dead.append(rip)
                continue
            r     = max_r * t
            alpha = int(210 * (1.0 - t))
            d     = max(4, int(r * 2) + 4)
            rs    = pygame.Surface((d, d), pygame.SRCALPHA)
            pygame.draw.circle(rs, (*color, alpha), (d // 2, d // 2), max(2, int(r)), 2)
            surf.blit(rs, (int(cx - d // 2), int(cy - d // 2)))
            rip[2] = r
        for d in dead:
            self._ripples.remove(d)

    def draw(self, surf: pygame.Surface, font_label: pygame.font.Font,
             now: float, target_midi: Optional[int] = None) -> None:
        """Draw keyboard. target_midi gets a pulsing practice-mode highlight."""
        target_pulse = 0.55 + 0.45 * math.sin(now * 3 * math.pi) if target_midi else 0.0

        # White keys
        for midi in range(MIDI_MIN, MIDI_MAX + 1):
            if is_black(midi):
                continue
            rect, _ = self._rects[midi]
            b       = self.brightness.get(midi, 0.0)
            color   = _lerp(_WK_BASE, _WK_ACTIVE, b)

            if b > 0.02:
                self._glow(surf, rect, _GLOW_WK, b)
            if midi == target_midi:
                self._glow(surf, rect, (255, 100, 40), target_pulse)

            pygame.draw.rect(surf, color, rect, border_radius=3)
            if b < 0.05:
                hi = pygame.Rect(rect.x + 2, rect.y + 2, rect.width - 4, max(1, rect.height // 8))
                pygame.draw.rect(surf, (248, 244, 236), hi, border_radius=2)
            pygame.draw.rect(surf, _WK_BORDER, rect, 1, border_radius=3)

            if midi == target_midi:
                bw = max(3, int(self.wkw * 0.08))
                pygame.draw.rect(surf, (255, int(80 + 60 * target_pulse), 30),
                                 rect, bw, border_radius=3)

            if midi % 12 == 0:
                oct_n = midi // 12 - 1
                lbl   = font_label.render(f"C{oct_n}", True, (112, 108, 132))
                surf.blit(lbl, (rect.centerx - lbl.get_width() // 2,
                                rect.bottom - lbl.get_height() - 5))

        self._draw_ripples(surf, now)

        # Black keys
        for midi in range(MIDI_MIN, MIDI_MAX + 1):
            if not is_black(midi):
                continue
            rect, _ = self._rects[midi]
            b       = self.brightness.get(midi, 0.0)
            color   = _lerp(_BK_BASE, _BK_ACTIVE, b)

            if b > 0.02:
                self._glow(surf, rect, _GLOW_BK, b)
            if midi == target_midi:
                self._glow(surf, rect, (255, 100, 40), target_pulse)

            pygame.draw.rect(surf, color, rect, border_radius=3)
            hi_r = pygame.Rect(rect.x + 3, rect.y + 3, rect.width - 6, min(18, rect.height // 5))
            pygame.draw.rect(surf, _lerp(_BK_HILITE, (65, 240, 240), b), hi_r, border_radius=2)
            pygame.draw.rect(surf, (52, 52, 66), rect, 1, border_radius=3)

            if midi == target_midi:
                bw = max(2, int(self.bkw * 0.12))
                pygame.draw.rect(surf, (255, int(80 + 60 * target_pulse), 30),
                                 rect, bw, border_radius=3)
