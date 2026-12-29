"""Quant Lab brand: the PulsEdge design of Dec 2026 (one blue, black, greys and white; Anek Latin) and the Quant Lab
mark, three cube columns on the same isometric grid as the PulsEdge crystal. Shared by report.py and the dashboards."""

BLUE, BLUE_DEEP, INK, INK2, MUTED, LINE, SOFT = "#2b10ff", "#1d06c7", "#000000", "#333333", "#5c5c5c", "#d6d6d6", "#f2f2f2"
GREEN, RED = "#0a7a3e", "#c81e2b"          # results only (rupees or R), never decoration
ON_WHITE = ("#8d80ff", "#2b10ff", "#12008c")  # mark faces: tops, left, right
ON_BLUE = ("#ffffff", "#b9b0ff", "#8073ff")
ON_BLACK = ("#ffffff", "#9d90ff", "#4a33ff")
FONT_CSS = "https://fonts.googleapis.com/css2?family=Anek+Latin:wdth,wght@75..125,100..800&display=swap"
FONT_TTF = "https://raw.githubusercontent.com/google/fonts/main/ofl/aneklatin/AnekLatin%5Bwdth%2Cwght%5D.ttf"

MARK_W = 86.63
MARK = {
    "all": "M57.72 8.36L57.72 41.64L43.31 33.32L28.89 41.65L28.87 41.64L28.87 41.66L28.85 41.67L28.87 41.68L28.87 74.95L14.46 66.63L0.03 74.96L0.02 74.95L0.02 74.97L0.00 74.98L0.02 74.99L0.02 91.65L14.44 99.98L14.44 100.00L14.46 99.99L14.48 100.00L14.48 99.98L28.90 91.65L28.90 75.01L43.30 83.32L43.30 83.34L43.31 83.33L43.33 83.34L43.33 83.32L57.76 74.99L57.76 58.35L72.15 66.66L72.15 66.68L72.17 66.67L72.18 66.68L72.18 66.66L86.61 58.33L86.61 8.36L86.63 8.35L86.61 8.34L86.61 8.32L86.59 8.33L72.17 0.00L57.74 8.33L57.72 8.32L57.72 8.34L57.71 8.35Z",
    "t": "M57.74 8.35L72.17 16.68L86.59 8.35L72.17 0.02ZM43.31 33.34L28.89 41.67L43.31 50.00L57.74 41.67ZM14.46 83.31L28.89 74.98L14.46 66.65L0.03 74.98Z",
    "l": "M57.74 8.35L57.74 58.32L72.17 66.65L72.17 16.68ZM28.89 74.98L43.31 83.31L43.31 50.00L28.89 41.67ZM0.03 74.98L0.03 91.64L14.46 99.97L14.46 83.31Z",
    "r": "M72.17 66.65L86.59 58.32L86.59 8.35L72.17 16.68ZM43.31 50.00L43.31 83.31L57.74 74.98L57.74 41.67ZM14.46 99.97L28.89 91.64L28.89 74.98L14.46 83.31Z",
}


def mark_svg(colours=ON_WHITE, height=None, cls=""):
    """The mark as inline SVG in three colours (tops, left faces, right faces)."""
    t, l, r = colours
    size = ' height="%s" width="%.1f"' % (height, height * MARK_W / 100) if height else ""
    return ('<svg%s viewBox="0 0 %s 100"%s aria-hidden="true"><path d="%s" fill="%s"/><path d="%s" fill="%s"/>'
            '<path d="%s" fill="%s"/><path d="%s" fill="%s"/></svg>') % (
        ' class="%s"' % cls if cls else "", MARK_W, size, MARK["all"], l, MARK["t"], t, MARK["l"], l, MARK["r"], r)
