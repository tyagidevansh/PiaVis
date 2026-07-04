import pygame
from typing import Dict, List, Optional, Tuple

MIDI_MIN = 36   # C2
MIDI_MAX = 96   # C7

NOTE_NAMES = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B']

_SEMI_WHITE = {0: 0, 2: 1, 4: 2, 5: 3, 7: 4, 9: 5, 11: 6}
_SEMI_BLACK = {1: 0.5, 3: 1.5, 6: 3.5, 8: 4.5, 10: 5.5}

_IS_BLACK_SET = frozenset(_SEMI_BLACK)
_IS_WHITE_SET = frozenset(_SEMI_WHITE)

_WK_BASE     = (232, 228, 218)  
_WK_ACTIVE   = (255, 205, 45)    
_WK_BORDER   = (86,  84,  98)
_WK_HILITE   = (248, 244, 236)   

_BK_BASE     = (22,  22,  30)   
_BK_ACTIVE   = (35,  215, 215) 
_BK_BORDER   = (52,  52,  66)
_BK_HILITE   = (42,  42,  58)  

_GLOW_WHITE  = (255, 180, 20) 
_GLOW_BLACK  = (0,   200, 205) 


def _lerp(c1: tuple, c2: tuple, t: float) -> tuple:
    t = max(0.0, min(1.0, t))
    return tuple(int(c1[i] + (c2[i] - c1[i]) * t) for i in range(3))


def is_black(midi: int) -> bool:
    return (midi % 12) in _IS_BLACK_SET


class PianoKeyboard:
    def __init__(self, x: int, y: int, width: int,
                 white_h: int, black_h: int) -> None:
        self.x       = x
        self.y       = y
        self.width   = width
        self.white_h = white_h
        self.black_h = black_h

        self._white_midis = [m for m in range(MIDI_MIN, MIDI_MAX + 1) if not is_black(m)]
        self.n_white = len(self._white_midis)  
        self.wkw     = width / self.n_white    
        self.bkw     = self.wkw * 0.62        

        self._rects: Dict[int, Tuple[pygame.Rect, bool]] = {}
        self._build_rects()

        self.brightness: Dict[int, float]  = {}   
        self._last_seen: Dict[int, float]  = {}   
        self._prev_active: Optional[int]   = None

        self._ripples: List[list] = []

    def _build_rects(self) -> None:
        for midi in range(MIDI_MIN, MIDI_MAX + 1):
            oct_idx  = (midi - MIDI_MIN) // 12  
            semitone = midi % 12

            if semitone in _IS_WHITE_SET:
                col = oct_idx * 7 + _SEMI_WHITE[semitone]
                rx  = self.x + col * self.wkw
                self._rects[midi] = (
                    pygame.Rect(int(rx), self.y,
                                max(1, int(self.wkw) - 1), self.white_h),
                    False,
                )
            else:
                col = oct_idx * 7 + _SEMI_BLACK[semitone]
                rx  = self.x + col * self.wkw - self.bkw / 2
                self._rects[midi] = (
                    pygame.Rect(int(rx), self.y,
                                max(1, int(self.bkw)), self.black_h),
                    True,
                )

    def update(self, active_midi: Optional[int], now: float,
               hold: float = 0.20, decay: float = 2.0) -> None:

        if active_midi is not None:
            self.brightness[active_midi] = 1.0
            self._last_seen[active_midi] = now

            if active_midi != self._prev_active:
                rect, blk = self._rects.get(active_midi, (None, False))
                if rect is not None:
                    mid_y = self.y + (self.black_h if blk else self.white_h) // 2
                    clr   = _BK_ACTIVE if blk else _WK_ACTIVE
                    self._ripples.append(
                        [rect.centerx, mid_y, 0.0, 85.0, now, clr]
                    )

        self._prev_active = active_midi

        for midi in list(self._last_seen):
            if midi == active_midi:
                continue
            elapsed = now - self._last_seen[midi]
            if elapsed < hold:
                self.brightness[midi] = 1.0
            elif elapsed < hold + decay:
                progress = (elapsed - hold) / decay
                self.brightness[midi] = (1.0 - progress) ** 2
            else:
                self.brightness.pop(midi, None)
                self._last_seen.pop(midi, None)

    @staticmethod
    def _glow(surf: pygame.Surface, rect: pygame.Rect,
              color: tuple, brightness: float) -> None:
        for expand, alpha_frac in ((20, 0.18), (11, 0.32), (5, 0.52)):
            alpha = int(brightness * alpha_frac * 255)
            if alpha < 2:
                continue
            gr = rect.inflate(expand * 2, expand * 2)
            gs = pygame.Surface((gr.width, gr.height), pygame.SRCALPHA)
            pygame.draw.rect(gs, (*color, alpha),
                             (0, 0, gr.width, gr.height), border_radius=6)
            surf.blit(gs, gr.topleft)

    def _draw_ripples(self, surf: pygame.Surface, now: float) -> None:
        dead = []
        for rip in self._ripples:
            cx, cy, _, max_r, born, color = rip
            t = (now - born) / 0.70    # 700 ms lifetime
            if t >= 1.0:
                dead.append(rip)
                continue
            r     = max_r * t
            alpha = int(210 * (1.0 - t))
            d     = max(4, int(r * 2) + 4)
            rs    = pygame.Surface((d, d), pygame.SRCALPHA)
            pygame.draw.circle(rs, (*color, alpha),
                               (d // 2, d // 2), max(2, int(r)), 2)
            surf.blit(rs, (int(cx - d // 2), int(cy - d // 2)))
            rip[2] = r
        for d in dead:
            self._ripples.remove(d)

    def draw(self, surf: pygame.Surface,
             font_label: pygame.font.Font, now: float) -> None:

        for midi in range(MIDI_MIN, MIDI_MAX + 1):
            if is_black(midi):
                continue
            rect, _ = self._rects[midi]
            b       = self.brightness.get(midi, 0.0)
            color   = _lerp(_WK_BASE, _WK_ACTIVE, b)

            if b > 0.02:
                self._glow(surf, rect, _GLOW_WHITE, b)

            pygame.draw.rect(surf, color, rect, border_radius=3)

            if b < 0.05:
                hi = pygame.Rect(rect.x + 2, rect.y + 2,
                                 rect.width - 4, max(1, rect.height // 8))
                pygame.draw.rect(surf, _WK_HILITE, hi, border_radius=2)

            pygame.draw.rect(surf, _WK_BORDER, rect, 1, border_radius=3)

            if midi % 12 == 0:
                oct_n = midi // 12 - 1
                lbl   = font_label.render(f"C{oct_n}", True, (112, 108, 132))
                surf.blit(lbl, (rect.centerx - lbl.get_width() // 2,
                                rect.bottom - lbl.get_height() - 5))

        self._draw_ripples(surf, now)

        for midi in range(MIDI_MIN, MIDI_MAX + 1):
            if not is_black(midi):
                continue
            rect, _ = self._rects[midi]
            b       = self.brightness.get(midi, 0.0)
            color   = _lerp(_BK_BASE, _BK_ACTIVE, b)

            if b > 0.02:
                self._glow(surf, rect, _GLOW_BLACK, b)

            pygame.draw.rect(surf, color, rect, border_radius=3)

            hi_r = pygame.Rect(rect.x + 3, rect.y + 3,
                               rect.width - 6, min(18, rect.height // 5))
            hi_c  = _lerp(_BK_HILITE, (65, 240, 240), b)
            pygame.draw.rect(surf, hi_c, hi_r, border_radius=2)

            pygame.draw.rect(surf, _BK_BORDER, rect, 1, border_radius=3)
