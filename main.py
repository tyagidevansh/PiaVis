import sys
import math
import time
import queue
from typing import Optional

import pygame

from detector import PitchDetector, midi_to_name, midi_to_freq
from keyboard import PianoKeyboard

WIN_W  = 1400
WIN_H  = 620
FPS    = 60
TITLE  = "Piano Visualiser  ·  61-key  ·  C2–C7"

KB_X  = 20
KB_W  = WIN_W - 40     
KB_Y  = 248          
WK_H  = WIN_H - KB_Y - 12
BK_H  = int(WK_H * 0.62)

_BG_TOP   = (8,   8,  18)
_BG_BOT   = (14, 14,  30)
_PANEL    = (11, 11,  22)
_SEP      = (36, 36,  62)
_TEXT_PRI = (228, 223, 255)
_TEXT_SEC = (138, 134, 162)
_ACCENT   = (105, 105, 225)
_BAR_BG   = (30,  30,  50)
_BAR_RMS  = (75,  190, 255)
_BAR_CONF = (255, 188,  48)


def _make_bg(w: int, h: int) -> pygame.Surface:
    surf = pygame.Surface((w, h))
    for y in range(h):
        t = y / h
        c = tuple(int(_BG_TOP[i] + (_BG_BOT[i] - _BG_TOP[i]) * t) for i in range(3))
        pygame.draw.line(surf, c, (0, y), (w, y))
    return surf


def _bar(surf: pygame.Surface, x: int, y: int, w: int, h: int,
         value: float, color: tuple) -> None:
    pygame.draw.rect(surf, _BAR_BG, (x, y, w, h), border_radius=h // 2)
    fill = max(0, min(w, int(w * value)))
    if fill > 0:
        pygame.draw.rect(surf, color, (x, y, fill, h), border_radius=h // 2)


def _pulse(now: float, speed: float = 1.8) -> float:
    return 0.5 + 0.5 * math.sin(now * speed * math.pi)


def _draw_hud(surf: pygame.Surface,
              fonts: tuple,
              display_midi: Optional[int],
              freq: float,
              confidence: float,
              rms: float,
              rms_threshold: float,
              now: float) -> None:

    font_huge, font_large, font_med, font_small = fonts
    cx = WIN_W // 2

    pygame.draw.rect(surf, _PANEL, (0, 0, WIN_W, KB_Y))
    pygame.draw.line(surf, _SEP, (0, KB_Y - 1), (WIN_W, KB_Y - 1), 1)

    if display_midi is not None:
        note_str = midi_to_name(display_midi)
        letters  = note_str[:-1]   
        digit    = note_str[-1]    

        lbl_note = font_huge.render(letters, True, _TEXT_PRI)
        lbl_oct  = font_large.render(digit,  True, _TEXT_SEC)

        total_w  = lbl_note.get_width() + 4 + lbl_oct.get_width()
        nx, ny   = cx - total_w // 2, 18

        surf.blit(lbl_note, (nx, ny))
        surf.blit(lbl_oct,  (nx + lbl_note.get_width() + 4,
                              ny + lbl_note.get_height() - lbl_oct.get_height() - 2))

        if freq > 0:
            lbl_freq = font_med.render(f"{freq:.2f} Hz", True, _TEXT_SEC)
            fy = ny + lbl_note.get_height() + 2
            surf.blit(lbl_freq, (cx - lbl_freq.get_width() // 2, fy))

            expected = midi_to_freq(display_midi)
            cents    = 1200.0 * math.log2(freq / expected)
            cent_col = (
                (95,  255, 115) if abs(cents) < 10
                else (255, 180,  50) if abs(cents) < 30
                else (255,  70,  70)
            )
            lbl_cent = font_small.render(f"{cents:+.1f} ¢", True, cent_col)
            surf.blit(lbl_cent, (cx - lbl_cent.get_width() // 2,
                                 fy + lbl_freq.get_height() + 3))
    else:
        col = tuple(int(c * 0.75) for c in _TEXT_SEC)
        lbl = font_large.render("Listening…", True, col)
        ly  = 55
        surf.blit(lbl, (cx - lbl.get_width() // 2, ly))

        for i in range(3):
            phase = _pulse(now * 1.5 + i * 0.30)
            da    = int(45 + 200 * phase)
            ds    = pygame.Surface((12, 12), pygame.SRCALPHA)
            pygame.draw.circle(ds, (*_ACCENT, da), (6, 6), 5)
            surf.blit(ds, (cx - 18 + i * 18, ly + lbl.get_height() + 14))

    lx = 44
    surf.blit(font_small.render("VOLUME", True, _TEXT_SEC), (lx, 26))
    _bar(surf, lx, 50, 200, 11, min(1.0, rms / 0.28), _BAR_RMS)

    tick_x = lx + int(200 * min(1.0, rms_threshold / 0.28))
    pygame.draw.line(surf, (215, 65, 65), (tick_x, 46), (tick_x, 66), 2)
    surf.blit(font_small.render("gate", True, (195, 60, 60)),
              (tick_x - 14, 68))
    surf.blit(font_small.render(f"{rms:.4f}", True, _TEXT_SEC), (lx, 86))

    rx = WIN_W - 44 - 200
    surf.blit(font_small.render("SIGNAL", True, _TEXT_SEC), (rx, 26))
    _bar(surf, rx, 50, 200, 11, confidence, _BAR_CONF)
    surf.blit(font_small.render(f"{confidence:.3f}", True, _TEXT_SEC), (rx, 68))

    hint = "↑ / ↓  Noise gate      Q  Quit"
    lbl_h = font_small.render(hint, True, (58, 58, 88))
    surf.blit(lbl_h, (cx - lbl_h.get_width() // 2,
                      KB_Y - lbl_h.get_height() - 7))


def main() -> None:
    pygame.init()
    pygame.display.set_caption(TITLE)
    screen = pygame.display.set_mode(
        (WIN_W, WIN_H), pygame.HWSURFACE | pygame.DOUBLEBUF
    )
    clock = pygame.time.Clock()

    bg = _make_bg(WIN_W, WIN_H)

    def _font(names: list, size: int) -> pygame.font.Font:
        for name in names:
            try:
                f = pygame.font.SysFont(name, size)
                if f:
                    return f
            except Exception:
                pass
        return pygame.font.Font(None, size)

    _pref = ["segoeui", "segoe ui", "calibri", "helvetica", "arial"]
    fonts = (
        _font(_pref, 100),
        _font(_pref, 52),  
        _font(_pref, 32),   
        _font(_pref, 19),    
    )
    font_label = _font(_pref, 16)   

    piano = PianoKeyboard(KB_X, KB_Y, KB_W, WK_H, BK_H)

    detector = PitchDetector()
    try:
        detector.start()
    except Exception as exc:
        print(f"\n[ERROR] Cannot open microphone: {exc}")
        print("        Check that a microphone is connected and not in use.")
        pygame.quit()
        sys.exit(1)

    print(f"\n  Piano Visualiser  —  {TITLE}")
    print(f"  Noise gate : {detector.rms_threshold:.4f}  (Up/Down arrows to adjust)")
    print( "  Press Q or close the window to quit.\n")

    active_midi:   Optional[int] = None  
    display_midi:  Optional[int] = None  
    display_until: float         = 0.0

    last_freq: float = 0.0   
    last_conf: float = 0.0  
    last_rms:  float = 0.0   

    running = True
    while running:
        now = time.monotonic()

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.KEYDOWN:
                if event.key in (pygame.K_q, pygame.K_ESCAPE):
                    running = False
                elif event.key == pygame.K_UP:
                    detector.rms_threshold = min(0.25, detector.rms_threshold + 0.002)
                    print(f"  Gate -> {detector.rms_threshold:.4f}")
                elif event.key == pygame.K_DOWN:
                    detector.rms_threshold = max(0.002, detector.rms_threshold - 0.002)
                    print(f"  Gate -> {detector.rms_threshold:.4f}")

        latest = None
        try:
            while True:
                latest = detector.result_queue.get_nowait()
        except queue.Empty:
            pass

        if latest is not None:
            det_midi, det_freq, det_conf, last_rms = latest
            active_midi = det_midi
            if det_freq > 0:
                last_freq = det_freq
                last_conf = det_conf

        if active_midi is not None:
            display_midi  = active_midi
            display_until = now + 2.5
        elif now > display_until:
            display_midi = None

        piano.update(active_midi, now)

        screen.blit(bg, (0, 0))

        piano.draw(screen, font_label, now)

        _draw_hud(
            screen, fonts,
            display_midi,
            last_freq if display_midi is not None else 0.0,
            last_conf, last_rms,
            detector.rms_threshold, now,
        )

        pygame.display.flip()
        clock.tick(FPS)

    detector.stop()
    pygame.quit()
    sys.exit(0)


if __name__ == "__main__":
    main()
