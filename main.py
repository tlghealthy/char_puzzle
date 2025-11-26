import pygame
import random
import string
import sys

# 720p window
WIN_W, WIN_H = 1280, 720
# How much of the window the glyph should occupy (0.92 = 92%)
FILL_RATIO = 0.92

def random_char():
    # All printable characters except whitespace
    chars = [c for c in string.printable if c not in string.whitespace]
    return random.choice(chars)

def best_font_for_char(char, target_w, target_h):
    """Binary search the largest font size that fits within target box."""
    lo, hi = 8, 2000  # reasonable bounds for font size
    best_size = lo
    while lo <= hi:
        mid = (lo + hi) // 2
        font = pygame.font.Font(None, mid)  # default font
        w, h = font.size(char)
        if w <= target_w and h <= target_h:
            best_size = mid
            lo = mid + 1
        else:
            hi = mid - 1
    return pygame.font.Font(None, best_size)

def render_char(screen, char):
    screen.fill((0, 0, 0))
    # Fit box with padding so glyph nearly fills screen
    target_w = int(WIN_W * FILL_RATIO)
    target_h = int(WIN_H * FILL_RATIO)
    font = best_font_for_char(char, target_w, target_h)
    glyph = font.render(char, True, (255, 255, 255))
    rect = glyph.get_rect(center=(WIN_W // 2, WIN_H // 2))
    screen.blit(glyph, rect)
    pygame.display.flip()

def main():
    pygame.init()
    pygame.display.set_caption("Big Random Character")
    screen = pygame.display.set_mode((WIN_W, WIN_H))
    clock = pygame.time.Clock()

    char = random_char()
    render_char(screen, char)

    running = True
    while running:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.KEYDOWN:
                if event.key in (pygame.K_ESCAPE, pygame.K_q):
                    running = False
                elif event.key == pygame.K_SPACE:
                    char = random_char()
                    render_char(screen, char)

        clock.tick(60)

    pygame.quit()
    sys.exit()

if __name__ == "__main__":
    main()
