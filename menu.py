"""menu.py — Main menu screen."""
import math
import random
import pygame
from typing import Optional


_BG1 = (6,  6, 16)
_BG2 = (12, 10, 26)
_T1  = (228, 222, 255)
_T2  = (140, 134, 164)
_SEP = (34, 30, 58)

_CARD_PRAC   = ((28, 20, 68),  (80,  50, 180))   # purple gradient
_CARD_SONG   = ((16, 36, 54),  (30, 140, 180))   # teal gradient
_CARD_H_OFF  = (1.0, 1.0, 1.0)                   # hover additive brightness
_BORDER_PRAC = (105, 75,  220)
_BORDER_SONG = (35,  195, 215)

_PREF = ["segoeui", "segoe ui", "calibri", "helvetica", "arial"]


def _sf(names, size):
    for n in names:
        try:
            f = pygame.font.SysFont(n, size)
            if f:
                return f
        except Exception:
            pass
    return pygame.font.Font(None, size)


def _grad_rect(surf, r, c1, c2, vertical=True):
    for i in range(r.height if vertical else r.width):
        t = i / max(1, (r.height if vertical else r.width) - 1)
        c = tuple(int(c1[j] + (c2[j] - c1[j]) * t) for j in range(3))
        if vertical:
            pygame.draw.line(surf, c, (r.x, r.y + i), (r.x + r.width, r.y + i))
        else:
            pygame.draw.line(surf, c, (r.x + i, r.y), (r.x + i, r.y + r.height))


class _Particle:
    def __init__(self, w, h):
        self.w, self.h = w, h
        self.x = random.random() * w
        self.y = random.random() * h
        self.vx = random.uniform(-15, 15)
        self.vy = random.uniform(-8, 8)
        self.r  = random.randint(1, 3)
        self.a  = random.randint(30, 140)

    def update(self, dt):
        self.x = (self.x + self.vx * dt) % self.w
        self.y = (self.y + self.vy * dt) % self.h


class MenuScreen:
    def __init__(self, highscores=None):
        self._hs    = highscores
        self._hover = None          # "practice" | "song"
        self._t     = 0.0
        self._particles = []
        self._card_prac: Optional[pygame.Rect] = None
        self._card_song: Optional[pygame.Rect] = None
        self._last_size = (0, 0)

    def _ensure_particles(self, w, h):
        if (w, h) != self._last_size or not self._particles:
            self._particles = [_Particle(w, h) for _ in range(32)]
            self._last_size = (w, h)

    def update(self, events, dt: float) -> Optional[str]:
        self._t += dt
        w, h = pygame.display.get_surface().get_size()
        self._ensure_particles(w, h)
        for p in self._particles:
            p.update(dt)

        mx, my = pygame.mouse.get_pos()
        self._hover = None
        if self._card_prac and self._card_prac.collidepoint(mx, my):
            self._hover = "practice"
        elif self._card_song and self._card_song.collidepoint(mx, my):
            self._hover = "song"

        for e in events:
            if e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
                if self._hover == "practice":
                    return "practice"
                if self._hover == "song":
                    return "song"
            if e.type == pygame.KEYDOWN:
                if e.key == pygame.K_1:
                    return "practice"
                if e.key == pygame.K_2:
                    return "song"
        return None

    def draw(self, surf: pygame.Surface, fonts: dict, layout) -> None:
        w, h = surf.get_size()

        # Background gradient
        for y in range(h):
            t = y / h
            c = tuple(int(_BG1[i] + (_BG2[i] - _BG1[i]) * t) for i in range(3))
            pygame.draw.line(surf, c, (0, y), (w, y))

        # Particles
        for p in self._particles:
            ps = pygame.Surface((p.r * 2 + 2, p.r * 2 + 2), pygame.SRCALPHA)
            pygame.draw.circle(ps, (180, 170, 255, p.a), (p.r + 1, p.r + 1), p.r)
            surf.blit(ps, (int(p.x - p.r), int(p.y - p.r)))

        # Title
        pulse = 0.5 + 0.5 * math.sin(self._t * 0.8)
        f_title = fonts.get("title", fonts["huge"])
        lbl = f_title.render("Piano Vis", True, _T1)
        glow_s = pygame.Surface((lbl.get_width() + 40, lbl.get_height() + 20), pygame.SRCALPHA)
        lbl_g  = f_title.render("Piano Vis", True, (100, 80, 200))
        for dx, dy in ((-2, 0), (2, 0), (0, -2), (0, 2)):
            glow_s.blit(lbl_g, (20 + dx, 10 + dy))
        glow_s.set_alpha(int(80 + 60 * pulse))
        tx = w // 2 - lbl.get_width() // 2
        ty = int(h * 0.07)
        surf.blit(glow_s, (tx - 20, ty - 10))
        surf.blit(lbl, (tx, ty))

        sub = fonts["small"].render("Your Piano Learning Companion", True, _T2)
        surf.blit(sub, (w // 2 - sub.get_width() // 2, ty + lbl.get_height() + 6))

        # Cards
        card_w = min(int(w * 0.38), 500)
        card_h = min(int(h * 0.40), 340)
        gap    = int(w * 0.04)
        total  = card_w * 2 + gap
        cx     = (w - total) // 2
        cy     = int(h * 0.28)

        self._card_prac = pygame.Rect(cx, cy, card_w, card_h)
        self._card_song = pygame.Rect(cx + card_w + gap, cy, card_w, card_h)

        self._draw_card(surf, fonts, self._card_prac, "practice",
                        _CARD_PRAC, _BORDER_PRAC,
                        "♪  Note Practice",
                        ["Play random notes before time", "runs out.  Score builds speed.",
                         "", "Press  1  to start"])

        self._draw_card(surf, fonts, self._card_song, "song",
                        _CARD_SONG, _BORDER_SONG,
                        "♫  Song Learning",
                        ["Import a MIDI file and play", "along with falling notes.",
                         "", "Press  2  to start"])

        # High score ribbon
        if self._hs:
            best = self._hs.get_practice_best()
            if best > 0:
                rib = fonts["med"].render(f"Practice best:  {best}  notes", True, (200, 190, 255))
                surf.blit(rib, (w // 2 - rib.get_width() // 2, cy + card_h + 28))

        # Footer
        foot = fonts["tiny"].render(
            "F11  Fullscreen   ·   Q / Esc  Quit", True, (50, 48, 72))
        surf.blit(foot, (w // 2 - foot.get_width() // 2, h - 30))

    def _draw_card(self, surf, fonts, rect, key,
                   grad_colors, border_col, title, lines):
        hover = self._hover == key
        radius = 16

        # Shadow
        sh = pygame.Surface((rect.width + 16, rect.height + 16), pygame.SRCALPHA)
        pygame.draw.rect(sh, (0, 0, 0, 80),
                         (0, 0, sh.get_width(), sh.get_height()), border_radius=radius + 4)
        surf.blit(sh, (rect.x - 8, rect.y + 8))

        # Card body gradient
        _grad_rect(surf, rect, grad_colors[0], grad_colors[1])

        # Inner highlight (top rim)
        hi = pygame.Rect(rect.x + 2, rect.y + 2, rect.width - 4, 3)
        pygame.draw.rect(surf, (255, 255, 255), hi, border_radius=2)

        # Hover glow
        if hover:
            gs = pygame.Surface((rect.width + 28, rect.height + 28), pygame.SRCALPHA)
            pygame.draw.rect(gs, (*border_col, 70),
                             (0, 0, gs.get_width(), gs.get_height()),
                             border_radius=radius + 6)
            surf.blit(gs, (rect.x - 14, rect.y - 14))

        # Border
        bw = 3 if hover else 2
        pygame.draw.rect(surf, border_col, rect, bw, border_radius=radius)

        # Clip and write text
        surf.set_clip(rect)
        ty = rect.y + 28
        t_surf = fonts["large"].render(title, True, (228, 222, 255))
        surf.blit(t_surf, (rect.x + 24, ty))
        ty += t_surf.get_height() + 14
        pygame.draw.line(surf, (*border_col, 120), (rect.x + 20, ty), (rect.right - 20, ty), 1)
        ty += 14
        for line in lines:
            lbl = fonts["small"].render(line, True, (180, 176, 210))
            surf.blit(lbl, (rect.x + 24, ty))
            ty += lbl.get_height() + 5
        surf.set_clip(None)
