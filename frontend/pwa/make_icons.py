#!/usr/bin/env python3
"""Desenha os ícones da aplicação instalada: um volante branco sobre verde (M3, extra do Filipe).

    python3 frontend/pwa/make_icons.py

Só biblioteca-padrão: um PNG é uma lista de linhas de pontos, comprimida com zlib. Os ícones
gerados estão no git (frontend/public/icons/); só se volta a correr isto para mudar o desenho.
"""

import math
import struct
import zlib
from pathlib import Path

GREEN, WHITE = (44, 122, 91), (255, 255, 255)
OUT = Path(__file__).resolve().parent.parent / "public" / "icons"
SAMPLES = 4  # 4 × 4 amostras por ponto: os contornos ficam suaves


def wheel(x, y):
    """O volante, em coordenadas de -1 a 1: um aro, o centro e três braços."""
    r = math.hypot(x, y)
    if 0.74 <= r <= 0.98 or r <= 0.24:
        return True
    if r > 0.74:
        return False
    # Os braços: esquerda, direita e baixo.
    return abs(y) <= 0.1 or (abs(x) <= 0.1 and y > 0)


def icon(size, scale, corner):
    """`scale`: quanto do ícone o volante ocupa; `corner`: raio dos cantos (0 = quadrado)."""
    rows = bytearray()
    for py in range(size):
        rows.append(0)  # cada linha do PNG começa pelo tipo de filtro (0 = nenhum)
        for px in range(size):
            white = inside = 0
            for i in range(SAMPLES * SAMPLES):
                x = 2 * (px + (i % SAMPLES + 0.5) / SAMPLES) / size - 1
                y = 2 * (py + (i // SAMPLES + 0.5) / SAMPLES) / size - 1
                dx, dy = max(abs(x) - 1 + corner, 0), max(abs(y) - 1 + corner, 0)
                if corner == 0 or math.hypot(dx, dy) <= corner:
                    inside += 1
                    white += wheel(x / scale, y / scale)
            mix = white / inside if inside else 0
            rows += bytes(round(g + (w - g) * mix) for g, w in zip(GREEN, WHITE, strict=True))
            rows.append(round(255 * inside / SAMPLES**2))
    return rows


def write_png(path, size, rows):
    def chunk(kind, data):
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))

    header = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)  # 8 bits por canal, RGBA
    path.write_bytes(
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(bytes(rows), 9))
        + chunk(b"IEND", b"")
    )
    print(f"{path.name}: {size} × {size}")


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    write_png(OUT / "icon-192.png", 192, icon(192, 0.68, 0.36))
    write_png(OUT / "icon-512.png", 512, icon(512, 0.68, 0.36))
    # "maskable": o Android corta-o em círculo ou gota, por isso o fundo vai até às pontas e o
    # desenho fica na zona segura. O iPhone também arredonda os cantos ele próprio.
    write_png(OUT / "maskable-512.png", 512, icon(512, 0.56, 0))
    write_png(OUT / "apple-touch-icon.png", 180, icon(180, 0.62, 0))
