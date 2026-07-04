from __future__ import annotations
import math
import random
import time
import pygame
from typing import Optional, Tuple

_BG       = (8, 8, 18)
_PANEL    = (14, 14, 28)
_T_PRI    = (228, 222, 255)
_T_SEC    = (140, 134, 164)
_GREEN    = (50, 220, 100)
_RED      = (220, 60, 60)
_AMBER    = (255, 205, 45)
_PURPLE   = (105, 75, 220)
_TEAL     = (35, 215, 215)
_SEP      = (34, 30, 58)

_NATURAL   = {0, 2, 4, 5, 7, 9, 11}          # C D E F G A B
_ALL_SEMI  = set(range(12))
_NAMES     = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B']
_MIDI_MIN  = 36
_MIDI_MAX  = 96


def _note_name(midi: int) -> str:
    return f"{_NAMES[midi % 12]}{midi // 12 - 1}"


def _build_pool(score: int) -> list[int]:
    if score < 5:                                        # Level 1: naturals, C4–B4
        rng, semi = range(60, 72), _NATURAL
    elif score < 15:                                     # Level 2: naturals, C3–B5
        rng, semi = range(48, 84), _NATURAL
    elif score < 30:                                     # Level 3: all, C3–B5
        rng, semi = range(48, 84), _ALL_SEMI
    else:                                                # Level 4: full keyboard
        rng, semi = range(_MIDI_MIN, _MIDI_MAX + 1), _ALL_SEMI
    return [m for m in rng if (m % 12) in semi]


def _timer_color(frac: float) -> Tuple[int, int, int]:
    if frac > 0.5:
        return _lerp(_AMBER, _GREEN, (frac - 0.5) * 2)
    else:
        return _lerp(_RED, _AMBER, frac * 2)


def _lerp(c1, c2, t):
    t = max(0.0, min(1.0, t))
    return tuple(int(c1[i] + (c2[i] - c1[i]) * t) for i in range(3))


class _Flash:
    def __init__(self, color, duration=0.35):
        self._color    = color
        self._duration = duration
        self._born     = time.monotonic()

    def alive(self) -> bool:
        return (time.monotonic() - self._born) < self._duration

    def draw(self, surf: pygame.Surface):
        t  = (time.monotonic() - self._born) / self._duration
        a  = int(160 * (1.0 - t))
        fs = pygame.Surface(surf.get_size(), pygame.SRCALPHA)
        fs.fill((*self._color, a))
        surf.blit(fs, (0, 0))


class PracticeMode:
    _TIMER_START = 5.0
    _TIMER_MIN   = 1.5
    _TIMER_STEP  = 0.12
    _AGREE_FRAMES = 2      # consecutive matching detections to accept
    _COOLDOWN    = 0.35    # s after correct before next note registered
    _TOLERANCE   = 1       # ± semitones

    def __init__(self, highscores=None):
        self._hs      = highscores
        self._score   = 0
        self._streak  = 0
        self._best    = highscores.get_practice_best() if highscores else 0
        self._timer   = self._TIMER_START
        self._timer_max = self._TIMER_START
        self._target: Optional[int] = None
        self._consec  = 0        # consecutive matching frames
        self._last_det: Optional[int] = None
        self._cooldown_until = 0.0
        self._state   = "playing"   # "playing" | "gameover"
        self._flash: Optional[_Flash] = None
        self._is_new_best = False
        self._popup_alpha = 0      # for the "CORRECT!" popup
        self._popup_text  = ""
        self._next_note()

    def _next_note(self):
        pool = _build_pool(self._score)
        # Avoid same note twice in a row
        choices = [m for m in pool if m != self._target]
        self._target = random.choice(choices if choices else pool)
        self._timer  = self._timer_max
        self._consec = 0
        self._last_det = None
        self._cooldown_until = time.monotonic() + 0.25   # brief grace at note onset

    def update(self, events, dt: float,
               detection: Optional[tuple], now: float) -> Optional[str]:
        if self._state == "gameover":
            return self._handle_gameover_events(events)
        return self._handle_playing(events, dt, detection, now)

    def _handle_playing(self, events, dt, detection, now):
        for e in events:
            if e.type == pygame.KEYDOWN and e.key in (pygame.K_ESCAPE,):
                return "menu"

        if self._flash and not self._flash.alive():
            self._flash = None

        # Cooldown: don't accept detection immediately after transition
        in_cooldown = now < self._cooldown_until

        if detection and not in_cooldown:
            midi, freq, conf, rms = detection
            if midi is not None and abs(midi - self._target) <= self._TOLERANCE:
                if midi == self._last_det:
                    self._consec += 1
                else:
                    self._consec = 1
                    self._last_det = midi
                if self._consec >= self._AGREE_FRAMES:
                    self._on_correct(now)
            else:
                self._consec = 0
                self._last_det = midi

        # Countdown
        self._timer -= dt
        if self._timer <= 0.0:
            self._on_timeout()

        return None

    def _on_correct(self, now: float):
        self._score  += 1
        self._streak += 1
        self._timer_max = max(self._TIMER_MIN,
                              self._timer_max - self._TIMER_STEP)
        self._flash        = _Flash(_GREEN)
        self._popup_text   = f"+1   streak {self._streak}" if self._streak > 2 else "+1"
        self._popup_alpha  = 255
        self._next_note()
        self._cooldown_until = now + self._COOLDOWN

    def _on_timeout(self):
        self._state = "gameover"
        self._flash = _Flash(_RED, duration=0.6)
        if self._hs:
            self._is_new_best = self._hs.add_practice_score(self._score)
            self._best = self._hs.get_practice_best()

    def _handle_gameover_events(self, events) -> Optional[str]:
        for e in events:
            if e.type == pygame.KEYDOWN:
                if e.key == pygame.K_RETURN or e.key == pygame.K_r:
                    return "practice"       # restart
                if e.key == pygame.K_ESCAPE or e.key == pygame.K_m:
                    return "menu"
            if e.type == pygame.MOUSEBUTTONDOWN:
                return "practice"
        return None

    def draw(self, surf: pygame.Surface, fonts: dict,
             layout, piano, now: float) -> None:
        w, h = surf.get_size()

        # Background
        for y in range(h):
            t = y / h
            c = tuple(int(_BG[i] + ((_PANEL[i] - _BG[i]) * t)) for i in range(3))
            pygame.draw.line(surf, c, (0, y), (w, y))

        if self._state == "playing":
            self._draw_playing(surf, fonts, layout, piano, now, w, h)
        else:
            self._draw_gameover(surf, fonts, w, h)

        if self._flash and self._flash.alive():
            self._flash.draw(surf)

    def _draw_playing(self, surf, fonts, layout, piano, now, w, h):
        hud_h = max(52, int(h * 0.07))
        pygame.draw.rect(surf, _PANEL, (0, 0, w, hud_h))
        pygame.draw.line(surf, _SEP, (0, hud_h), (w, hud_h), 1)

        sc_lbl = fonts["large"].render(f"Score  {self._score}", True, _T_PRI)
        surf.blit(sc_lbl, (20, (hud_h - sc_lbl.get_height()) // 2))

        best_lbl = fonts["small"].render(f"Best  {self._best}", True, _T_SEC)
        surf.blit(best_lbl, (w - best_lbl.get_width() - 20,
                              (hud_h - best_lbl.get_height()) // 2))

        # Level badge
        lvl = (1 if self._score < 5 else 2 if self._score < 15
               else 3 if self._score < 30 else 4)
        lv_lbl = fonts["small"].render(f"Level {lvl}", True, _PURPLE)
        surf.blit(lv_lbl, (w // 2 - lv_lbl.get_width() // 2,
                            (hud_h - lv_lbl.get_height()) // 2))

        content_top = hud_h + 8
        content_bot = layout.kb_y - 8
        content_h   = content_bot - content_top

        # Sub-label "Play this note:"
        sub = fonts["med"].render("Play this note:", True, _T_SEC)
        surf.blit(sub, (w // 2 - sub.get_width() // 2, content_top + int(content_h * 0.06)))

        # Note name (huge)
        note_str  = _note_name(self._target)
        letters   = note_str[:-1]
        digit     = note_str[-1]
        f_huge    = fonts["huge"]
        f_large   = fonts["large"]
        ln = f_huge.render(letters, True, _AMBER)
        dn = f_large.render(digit,  True, _T_SEC)
        total_w   = ln.get_width() + 4 + dn.get_width()
        note_y    = content_top + int(content_h * 0.18)
        nx        = w // 2 - total_w // 2
        surf.blit(ln, (nx, note_y))
        surf.blit(dn, (nx + ln.get_width() + 4,
                       note_y + ln.get_height() - dn.get_height() - 2))

        frac    = max(0.0, self._timer / self._timer_max)
        bar_y   = note_y + ln.get_height() + 18
        bar_x   = w // 4
        bar_w   = w // 2
        bar_h   = max(14, int(h * 0.022))
        pygame.draw.rect(surf, (30, 28, 50), (bar_x, bar_y, bar_w, bar_h),
                         border_radius=bar_h // 2)
        fill = max(0, int(bar_w * frac))
        if fill > 0:
            pygame.draw.rect(surf, _timer_color(frac),
                             (bar_x, bar_y, fill, bar_h),
                             border_radius=bar_h // 2)
        # remaining seconds
        t_lbl = fonts["small"].render(f"{self._timer:.1f} s", True, _T_SEC)
        surf.blit(t_lbl, (bar_x + bar_w + 10, bar_y + bar_h // 2 - t_lbl.get_height() // 2))

        # Streak display
        if self._streak >= 3:
            streak_txt = f"🔥  {self._streak}  streak"
            try:
                s_lbl = fonts["med"].render(streak_txt, True, (255, 160, 40))
            except Exception:
                s_lbl = fonts["med"].render(f"{self._streak}x streak", True, (255, 160, 40))
            surf.blit(s_lbl, (w // 2 - s_lbl.get_width() // 2, bar_y + bar_h + 12))

        # ── Keyboard ──────────────────────────────────────────────────────────
        piano.resize(layout.kb_x, layout.kb_y, layout.kb_w, layout.wk_h, layout.bk_h)
        det_midi = None
        if hasattr(self, "_last_det"):
            det_midi = self._last_det
        piano.update(det_midi, now)
        piano.draw(surf, fonts["tiny"], now, target_midi=self._target)

        # "Hint" — keyboard label at top of keyboard
        hint = fonts["tiny"].render("↑ ↓  Keyboard range shown below — find and play the highlighted key", True, _T_SEC)
        surf.blit(hint, (w // 2 - hint.get_width() // 2, layout.kb_y - hint.get_height() - 6))

    def _draw_gameover(self, surf, fonts, w, h):
        # Darken
        ov = pygame.Surface((w, h), pygame.SRCALPHA)
        ov.fill((0, 0, 0, 160))
        surf.blit(ov, (0, 0))

        cx, cy = w // 2, h // 2

        # Panel
        pw, ph = min(560, int(w * 0.55)), min(380, int(h * 0.50))
        panel  = pygame.Rect(cx - pw // 2, cy - ph // 2, pw, ph)
        pygame.draw.rect(surf, (18, 14, 40), panel, border_radius=20)
        pygame.draw.rect(surf, _PURPLE,     panel, 3,   border_radius=20)

        # GAME OVER
        go = fonts["huge"].render("GAME OVER", True, _RED)
        surf.blit(go, (cx - go.get_width() // 2, panel.y + 24))

        # Score
        sc = fonts["large"].render(f"Score: {self._score}", True, _AMBER)
        surf.blit(sc, (cx - sc.get_width() // 2, panel.y + 24 + go.get_height() + 12))

        # New best
        if self._is_new_best:
            nb = fonts["med"].render("🏆  New personal best!", True, _GREEN)
            surf.blit(nb, (cx - nb.get_width() // 2,
                           panel.y + 24 + go.get_height() + 12 + sc.get_height() + 14))

        best_lbl = fonts["small"].render(f"All-time best: {self._best}", True, _T_SEC)
        surf.blit(best_lbl, (cx - best_lbl.get_width() // 2, panel.bottom - 100))

        # Controls
        c1 = fonts["small"].render("Enter / click  →  Play again", True, _T_PRI)
        c2 = fonts["small"].render("Esc / M  →  Main menu", True, _T_SEC)
        surf.blit(c1, (cx - c1.get_width() // 2, panel.bottom - 65))
        surf.blit(c2, (cx - c2.get_width() // 2, panel.bottom - 38))
