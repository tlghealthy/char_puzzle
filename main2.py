import pygame
import random
import string
import sys

# --- Window / layout ---
WIN_W, WIN_H = 1280, 720
FILL_RATIO = 0.92
SNAP_PIX = 24            # distance threshold to snap a tile
RAND_OFFSET = 200        # max random scatter distance for initial shuffle

# --- Colors ---
BG = (10, 10, 12)
GHOST = (80, 80, 90, 60)   # ghost target tint (RGBA)
WHITE = (240, 240, 240)
HILITE = (255, 210, 90)
SOLVED = (120, 220, 140)

def random_char():
    chars = [c for c in string.printable if c not in string.whitespace]
    return random.choice(chars)

def best_font_for_char(char, target_w, target_h):
    lo, hi = 8, 3000
    best_size = lo
    while lo <= hi:
        mid = (lo + hi) // 2
        font = pygame.font.Font(None, mid)
        w, h = font.size(char)
        if w <= target_w and h <= target_h:
            best_size = mid
            lo = mid + 1
        else:
            hi = mid - 1
    return pygame.font.Font(None, best_size)

def render_big_char_surface(char):
    # Full window-sized surface with transparent background
    surf = pygame.Surface((WIN_W, WIN_H), pygame.SRCALPHA)
    tw, th = int(WIN_W * FILL_RATIO), int(WIN_H * FILL_RATIO)
    font = best_font_for_char(char, tw, th)
    glyph = font.render(char, True, WHITE)
    rect = glyph.get_rect(center=(WIN_W // 2, WIN_H // 2))
    surf.blit(glyph, rect)
    return surf

def clamp_rect_to_screen(rect):
    if rect.left < 0: rect.left = 0
    if rect.top < 0: rect.top = 0
    if rect.right > WIN_W: rect.right = WIN_W
    if rect.bottom > WIN_H: rect.bottom = WIN_H

class Piece:
    def __init__(self, image, correct_rect):
        # image is the sub-image from the full char surface (with alpha)
        self.image_orig = image.convert_alpha()
        self.angle = 0
        self.image = self.image_orig
        self.rect = self.image.get_rect(topleft=correct_rect.topleft)
        self.correct_center = correct_rect.center
        self.locked = False
        self.selected = False

    def set_center(self, pos):
        self.rect.center = pos
        clamp_rect_to_screen(self.rect)

    def rotate90(self):
        if self.locked: return
        self.angle = (self.angle + 90) % 360
        center = self.rect.center
        self.image = pygame.transform.rotate(self.image_orig, -self.angle)  # negative for intuitive direction
        self.rect = self.image.get_rect(center=center)
        clamp_rect_to_screen(self.rect)

    def try_snap(self):
        if self.locked: return
        # Only snap if angle is exactly 0 modulo 360
        if self.angle % 360 != 0:
            return
        cx, cy = self.rect.center
        tx, ty = self.correct_center
        if abs(cx - tx) <= SNAP_PIX and abs(cy - ty) <= SNAP_PIX:
            self.rect = self.image.get_rect(center=self.correct_center)
            self.locked = True

    def draw(self, screen):
        screen.blit(self.image, self.rect)
        if self.selected and not self.locked:
            pygame.draw.rect(screen, HILITE, self.rect, 3)
        if self.locked:
            pygame.draw.rect(screen, SOLVED, self.rect, 2)

def make_quadrants():
    # Return 4 pygame.Rects covering the window equally
    w2, h2 = WIN_W // 2, WIN_H // 2
    rects = [
        pygame.Rect(0,    0,    w2, h2),  # TL
        pygame.Rect(w2,   0,    w2, h2),  # TR
        pygame.Rect(0,    h2,   w2, h2),  # BL
        pygame.Rect(w2,   h2,   w2, h2),  # BR
    ]
    return rects

def build_pieces_from_surface(full_surf):
    pieces = []
    for qrect in make_quadrants():
        sub = pygame.Surface(qrect.size, pygame.SRCALPHA)
        sub.blit(full_surf, (0, 0), area=qrect)
        p = Piece(sub, qrect)
        pieces.append(p)
    return pieces

def shuffle_pieces(pieces):
    for p in pieces:
        # Random 0/90/180/270
        k = random.choice([0, 90, 180, 270])
        for _ in range(k // 90):
            p.rotate90()
        # Random translation (by center), then clamp
        ox = random.randint(-RAND_OFFSET, RAND_OFFSET)
        oy = random.randint(-RAND_OFFSET, RAND_OFFSET)
        cx, cy = p.rect.center
        p.set_center((cx + ox, cy + oy))

def draw_ghost_target(screen, full_surf):
    # Dimmed "ghost" so the player knows where to assemble
    ghost = full_surf.copy()
    # Apply uniform tint/alpha
    tint = pygame.Surface((WIN_W, WIN_H), pygame.SRCALPHA)
    tint.fill(GHOST)
    ghost.blit(tint, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
    screen.blit(ghost, (0, 0))

def topmost_piece_at(pieces, pos):
    # iterate from top to bottom; return first hit
    for p in reversed(pieces):
        if p.rect.collidepoint(pos):
            return p
    return None

def all_locked(pieces):
    return all(p.locked for p in pieces)

def new_puzzle():
    ch = random_char()
    full = render_big_char_surface(ch)
    pieces = build_pieces_from_surface(full)
    shuffle_pieces(pieces)
    return ch, full, pieces

def main():
    pygame.init()
    pygame.display.set_caption("Big Char 2×2 Jigsaw — LMB drag, RMB rotate 90°, Space new")
    screen = pygame.display.set_mode((WIN_W, WIN_H))
    clock = pygame.time.Clock()
    font_ui = pygame.font.Font(None, 28)
    font_big = pygame.font.Font(None, 72)

    char, full_surf, pieces = new_puzzle()
    dragging = False
    drag_offset = (0, 0)
    selected = None

    while True:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                pygame.quit(); sys.exit()
            elif event.type == pygame.KEYDOWN:
                if event.key in (pygame.K_ESCAPE, pygame.K_q):
                    pygame.quit(); sys.exit()
                if event.key == pygame.K_SPACE:
                    char, full_surf, pieces = new_puzzle()
                    selected = None
                    dragging = False
            elif event.type == pygame.MOUSEBUTTONDOWN:
                if event.button == 1:  # LMB: select / start drag
                    p = topmost_piece_at(pieces, event.pos)
                    if p:
                        # Update selection & bring to front
                        for x in pieces: x.selected = False
                        p.selected = True
                        selected = p
                        pieces.remove(p); pieces.append(p)
                        dragging = True
                        cx, cy = p.rect.center
                        mx, my = event.pos
                        drag_offset = (cx - mx, cy - my)
                elif event.button == 3:  # RMB: rotate selected (or piece under cursor)
                    p = selected or topmost_piece_at(pieces, event.pos)
                    if p and not p.locked:
                        p.rotate90()
                        p.try_snap()
            elif event.type == pygame.MOUSEBUTTONUP:
                if event.button == 1 and dragging:
                    dragging = False
                    if selected:
                        selected.try_snap()
            elif event.type == pygame.MOUSEMOTION and dragging and selected:
                mx, my = event.pos
                nx, ny = mx + drag_offset[0], my + drag_offset[1]
                selected.set_center((nx, ny))

        screen.fill(BG)
        draw_ghost_target(screen, full_surf)

        for p in pieces:
            p.draw(screen)

        # UI text
        tip = "LMB drag | RMB rotate | Space new | Esc quit"
        txt = font_ui.render(tip, True, (200, 200, 210))
        screen.blit(txt, (16, WIN_H - 36))

        if all_locked(pieces):
            solved = font_big.render("Solved!", True, SOLVED)
            screen.blit(solved, solved.get_rect(center=(WIN_W // 2, 50)))

        pygame.display.flip()
        clock.tick(60)

if __name__ == "__main__":
    main()
