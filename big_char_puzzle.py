import pygame
import random
import string
import sys
import json
import os

# --- Window / layout ---
# The puzzle is drawn into a 1280×720 window. These constants define the
# dimensions of the play area. If you wish to change the resolution you
# can adjust these values, but keep in mind that the pieces are sliced
# according to the full window size.
WIN_W, WIN_H = 1280, 720

FILL_RATIO = 0.92  # Percentage of the window the glyph occupies
SNAP_PIX = 24      # Distance threshold in pixels to snap a tile
RAND_OFFSET = 200  # Maximum random scatter distance for initial shuffle

# Name of the configuration file. The configuration controls which
# characters can appear, whether a watermark (ghost) image of the answer
# is shown, and how many pieces the puzzle is divided into.
CONFIG_FILE = "config.json"

# --- Colours (RGB and RGBA tuples) ---
# Background colour for the window.
BG = (10, 10, 12)
# Tint for the faint ghost image of the solution.
GHOST = (80, 80, 90, 60)
# Colour of the rendered glyph.
WHITE = (240, 240, 240)
# Outline colour for the currently selected piece.
HILITE = (255, 210, 90)
# Outline colour for pieces that have been correctly placed.
SOLVED = (120, 220, 140)


def load_config():
    """
    Load configuration from CONFIG_FILE if present. The configuration
    supports the following keys:

    - ``chars``: a string containing all possible characters the puzzle
      may randomly choose from. Whitespace characters are not
      recommended. If unspecified or invalid, all printable characters
      except whitespace will be used.
    - ``show_watermark``: a boolean controlling whether the faint ghost
      image of the completed character is shown underneath the pieces.
    - ``xsplits`` and ``ysplits``: integers controlling how many splits
      along the x‑axis and y‑axis should be made. The number of pieces
      will be (xsplits + 1) × (ysplits + 1). For example, xsplits=1
      and ysplits=1 yields a 2×2 puzzle, while xsplits=2 and
      ysplits=3 yields a 3×4 puzzle. Values less than 0 are treated
      as 0.

    Returns a dictionary of configuration values, falling back to
    sensible defaults when necessary.
    """
    # Default: non-whitespace printable chars; watermark enabled; 2×2 grid
    default_chars = "".join(c for c in string.printable if c not in string.whitespace)
    config = {
        "chars": default_chars,
        "show_watermark": True,
        "xsplits": 1,
        "ysplits": 1,
    }

    if not os.path.isfile(CONFIG_FILE):
        return config

    try:
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception as e:
        print(f"Warning: failed to load {CONFIG_FILE}: {e}")
        return config

    # Characters to choose from
    chars = data.get("chars", config["chars"])
    if not isinstance(chars, str) or len(chars) == 0:
        print("Warning: 'chars' in config is invalid, using default.")
        chars = config["chars"]

    # Watermark visibility
    show_watermark = data.get("show_watermark", config["show_watermark"])
    show_watermark = bool(show_watermark)

    # Number of splits along each axis (at least 0)
    def parse_split(value, default):
        try:
            v = int(value)
            return v if v >= 0 else default
        except Exception:
            return default

    xsplits = parse_split(data.get("xsplits", config["xsplits"]), config["xsplits"])
    ysplits = parse_split(data.get("ysplits", config["ysplits"]), config["ysplits"])

    config["chars"] = chars
    config["show_watermark"] = show_watermark
    config["xsplits"] = xsplits
    config["ysplits"] = ysplits
    return config


# Load configuration once at module import. Use uppercase name to indicate
# global constant. Changing values inside the loaded CONFIG will affect
# behaviour of functions that refer to it.
CONFIG = load_config()


def random_char() -> str:
    """Return a random character from the configured character set."""
    return random.choice(CONFIG["chars"])


def best_font_for_char(char: str, target_w: int, target_h: int) -> pygame.font.Font:
    """
    Find the largest font size such that the rendered character will fit
    within ``target_w`` × ``target_h`` pixels. A binary search over
    font sizes is used to quickly converge on the optimum. Uses the
    default system font via ``Font(None, size)``.
    """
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


def render_big_char_surface(char: str) -> pygame.Surface:
    """
    Render the supplied character onto a transparent surface the size of
    the window. The character is sized such that it fills roughly
    ``FILL_RATIO`` of the window in both dimensions. The returned
    surface has an alpha channel and can be used as the basis for
    slicing into puzzle pieces.
    """
    surf = pygame.Surface((WIN_W, WIN_H), pygame.SRCALPHA)
    tw, th = int(WIN_W * FILL_RATIO), int(WIN_H * FILL_RATIO)
    font = best_font_for_char(char, tw, th)
    glyph = font.render(char, True, WHITE)
    rect = glyph.get_rect(center=(WIN_W // 2, WIN_H // 2))
    surf.blit(glyph, rect)
    return surf


def clamp_rect_to_screen(rect: pygame.Rect) -> None:
    """
    Confine the rect to the bounds of the window. Adjusts the rect in
    place so that it remains fully on screen. Useful when moving
    puzzle pieces so they don't disappear off screen.
    """
    if rect.left < 0:
        rect.left = 0
    if rect.top < 0:
        rect.top = 0
    if rect.right > WIN_W:
        rect.right = WIN_W
    if rect.bottom > WIN_H:
        rect.bottom = WIN_H


class Piece:
    """
    Represents a single jigsaw piece. Holds the image for the piece,
    its current orientation and position, and knows how to draw itself
    with appropriate highlighting. Keeps track of the piece's correct
    centre for snapping into place when close enough and correctly
    oriented.
    """
    def __init__(self, image: pygame.Surface, correct_rect: pygame.Rect) -> None:
        # Original image with alpha; never modified directly after
        # construction. Rotations are applied to a copy.
        self.image_orig = image.convert_alpha()
        self.angle = 0
        self.image = self.image_orig
        self.rect = self.image.get_rect(topleft=correct_rect.topleft)
        self.correct_center = correct_rect.center
        self.locked = False
        self.selected = False

    def set_center(self, pos: tuple[int, int]) -> None:
        """Move the piece's centre to ``pos`` and clamp to screen."""
        self.rect.center = pos
        clamp_rect_to_screen(self.rect)

    def rotate90(self) -> None:
        """Rotate the piece 90 degrees clockwise (if not locked)."""
        if self.locked:
            return
        self.angle = (self.angle + 90) % 360
        centre = self.rect.center
        # Pygame uses counter‑clockwise rotation for positive angles, so
        # rotate by negative to achieve clockwise rotation.
        self.image = pygame.transform.rotate(self.image_orig, -self.angle)
        self.rect = self.image.get_rect(center=centre)
        clamp_rect_to_screen(self.rect)

    def try_snap(self) -> None:
        """
        If the piece is close enough to its correct centre and oriented
        correctly (angle divisible by 360), snap it into place and lock
        it. Otherwise, leave it where it is.
        """
        if self.locked:
            return
        if self.angle % 360 != 0:
            return
        cx, cy = self.rect.center
        tx, ty = self.correct_center
        if abs(cx - tx) <= SNAP_PIX and abs(cy - ty) <= SNAP_PIX:
            self.rect = self.image.get_rect(center=self.correct_center)
            self.locked = True

    def draw(self, screen: pygame.Surface) -> None:
        """
        Draw the piece on the screen. Draw a coloured outline if it is
        currently selected or locked.
        """
        screen.blit(self.image, self.rect)
        if self.selected and not self.locked:
            pygame.draw.rect(screen, HILITE, self.rect, 3)
        if self.locked:
            pygame.draw.rect(screen, SOLVED, self.rect, 2)


def make_rect_grid() -> list[pygame.Rect]:
    """
    Generate a grid of rectangles that partition the window into
    (xsplits + 1) columns and (ysplits + 1) rows. Each cell in the
    resulting grid corresponds to a jigsaw piece. The final column
    and row absorb any leftover pixels when the window size is not
    evenly divisible by the number of splits.
    """
    cols = CONFIG["xsplits"] + 1
    rows = CONFIG["ysplits"] + 1
    # Width and height for columns and rows except the last one
    base_w = WIN_W // cols
    base_h = WIN_H // rows
    rects: list[pygame.Rect] = []
    for r in range(rows):
        for c in range(cols):
            x = c * base_w
            y = r * base_h
            # Use remaining width/height for last column/row to cover
            # entire area exactly.
            w = base_w if c < cols - 1 else WIN_W - base_w * (cols - 1)
            h = base_h if r < rows - 1 else WIN_H - base_h * (rows - 1)
            rects.append(pygame.Rect(x, y, w, h))
    return rects


def build_pieces_from_surface(full_surf: pygame.Surface) -> list[Piece]:
    """
    Slice the full surface into pieces according to the configured
    splits. A new Piece instance is created for each cell of the
    grid. The sub‑surface is copied so that rotations do not affect
    neighbouring pieces.
    """
    pieces: list[Piece] = []
    for cell in make_rect_grid():
        # Create a new surface for the sub‑image; copy the alpha channel
        sub = pygame.Surface(cell.size, pygame.SRCALPHA)
        sub.blit(full_surf, (0, 0), area=cell)
        pieces.append(Piece(sub, cell))
    return pieces


def shuffle_pieces(pieces: list[Piece]) -> None:
    """
    Shuffle each piece by applying a random rotation (0, 90, 180 or
    270 degrees) and a random translation. After translation, each
    piece's position is clamped to ensure it remains on screen.
    """
    for p in pieces:
        k = random.choice([0, 90, 180, 270])
        for _ in range(k // 90):
            p.rotate90()
        ox = random.randint(-RAND_OFFSET, RAND_OFFSET)
        oy = random.randint(-RAND_OFFSET, RAND_OFFSET)
        cx, cy = p.rect.center
        p.set_center((cx + ox, cy + oy))


def draw_ghost_target(screen: pygame.Surface, full_surf: pygame.Surface) -> None:
    """
    Draw a dimmed version of the complete character surface onto the
    screen. This acts as a hint showing where pieces should fit. The
    dimming tint is applied via a BLEND_RGBA_MULT operation.
    """
    ghost = full_surf.copy()
    tint = pygame.Surface((WIN_W, WIN_H), pygame.SRCALPHA)
    tint.fill(GHOST)
    ghost.blit(tint, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
    screen.blit(ghost, (0, 0))


def topmost_piece_at(pieces: list[Piece], pos: tuple[int, int]) -> Piece | None:
    """
    Return the topmost piece under the given mouse position. Iterates
    through the pieces in reverse order to respect the draw order.
    """
    for p in reversed(pieces):
        if p.rect.collidepoint(pos):
            return p
    return None


def all_locked(pieces: list[Piece]) -> bool:
    """Return True if all pieces have been snapped and locked into place."""
    return all(p.locked for p in pieces)


def new_puzzle() -> tuple[str, pygame.Surface, list[Piece]]:
    """
    Create a new puzzle: pick a new random character, render it onto a
    surface, slice it into pieces and shuffle the pieces. Returns the
    character, full surface and the list of pieces.
    """
    ch = random_char()
    full = render_big_char_surface(ch)
    pieces = build_pieces_from_surface(full)
    shuffle_pieces(pieces)
    return ch, full, pieces


def main() -> None:
    """Entry point for running the puzzle game."""
    pygame.init()
    caption = (
        "Big Char Jigsaw — LMB drag | RMB rotate 90° | Space new | Esc quit"
    )
    pygame.display.set_caption(caption)
    screen = pygame.display.set_mode((WIN_W, WIN_H))
    clock = pygame.time.Clock()
    font_ui = pygame.font.Font(None, 28)
    font_big = pygame.font.Font(None, 72)

    char, full_surf, pieces = new_puzzle()
    dragging = False
    drag_offset = (0, 0)
    selected: Piece | None = None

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
                if event.button == 1:
                    p = topmost_piece_at(pieces, event.pos)
                    if p:
                        for x in pieces:
                            x.selected = False
                        p.selected = True
                        selected = p
                        # Bring to front by moving to end of list
                        pieces.remove(p); pieces.append(p)
                        dragging = True
                        cx, cy = p.rect.center
                        mx, my = event.pos
                        drag_offset = (cx - mx, cy - my)
                elif event.button == 3:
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

        # Draw watermark if configured
        if CONFIG["show_watermark"]:
            draw_ghost_target(screen, full_surf)

        for p in pieces:
            p.draw(screen)

        # UI text at bottom-left
        tip = "LMB drag | RMB rotate | Space new | Esc quit"
        txt = font_ui.render(tip, True, (200, 200, 210))
        screen.blit(txt, (16, WIN_H - 36))

        # If solved, display message at top
        if all_locked(pieces):
            solved = font_big.render("Solved!", True, SOLVED)
            screen.blit(solved, solved.get_rect(center=(WIN_W // 2, 50)))

        pygame.display.flip()
        clock.tick(60)


if __name__ == "__main__":
    main()