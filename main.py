"""
main.py — Piano Learning Tool entry point.

Keyboard shortcuts (global)
---------------------------
  F11        Toggle fullscreen
  Q / Esc    Quit (from menu)

Per-mode controls are listed in each mode's footer.
"""
from __future__ import annotations
import sys
import queue
import time
from dataclasses import dataclass

import pygame

from detector import PitchDetector
from keyboard import PianoKeyboard
from highscores import HighScores
from menu import MenuScreen
from mode_practice import PracticeMode
from mode_song import SongMode

# ── Preferred font stack ──────────────────────────────────────────────────────
_PREF = ["segoeui", "segoe ui", "calibri", "helvetica", "arial"]


def _sf(names, size):
    for n in names:
        try:
            f = pygame.font.SysFont(n, max(8, size))
            if f:
                return f
        except Exception:
            pass
    return pygame.font.Font(None, max(8, size))


def _make_fonts(win_h: int) -> dict:
    s = win_h / 780   # scale factor (reference height 780 px)
    return {
        "title": _sf(_PREF, int(88 * s)),
        "huge":  _sf(_PREF, int(80 * s)),
        "large": _sf(_PREF, int(46 * s)),
        "med":   _sf(_PREF, int(30 * s)),
        "small": _sf(_PREF, int(20 * s)),
        "tiny":  _sf(_PREF, int(15 * s)),
    }


# ── Layout ────────────────────────────────────────────────────────────────────
@dataclass
class Layout:
    win_w:  int
    win_h:  int
    # Keyboard geometry
    kb_x:   int
    kb_y:   int
    kb_w:   int
    wk_h:   int
    bk_h:   int


def _make_layout(win_w: int, win_h: int) -> Layout:
    margin = max(6, int(win_w * 0.008))
    wk_h   = max(80, int(win_h * 0.32))
    bk_h   = int(wk_h * 0.62)
    kb_y   = win_h - wk_h - 6
    return Layout(
        win_w=win_w, win_h=win_h,
        kb_x=margin,  kb_y=kb_y,
        kb_w=win_w - 2 * margin,
        wk_h=wk_h,    bk_h=bk_h,
    )


# ── Main ──────────────────────────────────────────────────────────────────────
def main():
    pygame.init()
    pygame.display.set_caption("Piano Vis  ·  Learning Tool")

    # Start windowed; user can go fullscreen with F11
    WIN_W, WIN_H = 1400, 820
    screen = pygame.display.set_mode((WIN_W, WIN_H), pygame.RESIZABLE)
    clock  = pygame.time.Clock()

    fonts  = _make_fonts(WIN_H)
    layout = _make_layout(WIN_W, WIN_H)
    piano  = PianoKeyboard()

    # Detector
    detector = PitchDetector()
    try:
        detector.start()
    except Exception as exc:
        print(f"[ERROR] Cannot open microphone: {exc}")
        pygame.quit()
        sys.exit(1)

    # High scores
    hs = HighScores()

    # State machine
    state: str = "menu"
    screen_obj = MenuScreen(hs)

    is_fullscreen = False
    pre_fs_size   = (WIN_W, WIN_H)

    latest_detection = None   # most-recent detector result

    running = True
    while running:
        dt  = clock.tick(60) / 1000.0
        now = time.monotonic()
        w, h = screen.get_size()

        # Drain detector queue — keep newest result only
        try:
            while True:
                latest_detection = detector.result_queue.get_nowait()
        except queue.Empty:
            pass

        # Compute layout
        layout = _make_layout(w, h)

        # ── Events ────────────────────────────────────────────────────────────
        events = pygame.event.get()
        for e in events:
            if e.type == pygame.QUIT:
                running = False
            elif e.type == pygame.KEYDOWN:
                if e.key == pygame.K_F11:
                    is_fullscreen = not is_fullscreen
                    if is_fullscreen:
                        pre_fs_size = screen.get_size()
                        screen = pygame.display.set_mode(
                            (0, 0), pygame.FULLSCREEN | pygame.HWSURFACE | pygame.DOUBLEBUF
                        )
                    else:
                        screen = pygame.display.set_mode(
                            pre_fs_size, pygame.RESIZABLE
                        )
                    w, h = screen.get_size()
                    fonts  = _make_fonts(h)
                    layout = _make_layout(w, h)
                elif e.key in (pygame.K_q, pygame.K_ESCAPE) and state == "menu":
                    running = False
            elif e.type == pygame.VIDEORESIZE:
                # Recreate fonts when window size changes significantly
                fonts  = _make_fonts(h)
                layout = _make_layout(w, h)

        # ── State machine ─────────────────────────────────────────────────────
        action = screen_obj.update(events, dt, latest_detection, now)  # type: ignore[call-arg]

        if action == "menu":
            state      = "menu"
            screen_obj = MenuScreen(hs)
        elif action == "practice":
            state      = "practice"
            screen_obj = PracticeMode(hs)
        elif action == "song":
            state      = "song"
            screen_obj = SongMode()

        # Draw
        screen_obj.draw(screen, fonts, layout, piano, now)
        pygame.display.flip()

    # ── Cleanup ───────────────────────────────────────────────────────────────
    detector.stop()
    pygame.quit()
    sys.exit(0)


# ── Compat shim: menu.update() takes (events, dt) not (events, dt, det, now) ─
# Patch update signatures to a unified interface where unused args are ignored.

_orig_menu_update = MenuScreen.update

def _menu_update_shim(self, events, dt, detection=None, now=None):
    return _orig_menu_update(self, events, dt)

MenuScreen.update = _menu_update_shim   # type: ignore[method-assign]


_orig_menu_draw = MenuScreen.draw

def _menu_draw_shim(self, surf, fonts, layout, piano=None, now=None):
    return _orig_menu_draw(self, surf, fonts, layout)

MenuScreen.draw = _menu_draw_shim   # type: ignore[method-assign]


if __name__ == "__main__":
    main()
