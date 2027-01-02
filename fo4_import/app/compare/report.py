"""Every version of many objects measured against the game's own: a table, and a picture sheet for each object.

See: docs/fork/fo4_model_compare.md#measures
"""

from pathlib import Path

from PIL import Image, ImageDraw

from fo4_import.app.compare.bench import Bench
from fo4_import.app.compare.library import Library
from fo4_import.app.compare.measure import PORTRAIT

HEADER = ('model', 'placed', 'version', 'triangles', 'texels a unit', 'outline', 'color', 'difference')
#: The height of a picture's caption.
CAPTION = 34


def chosen(library: Library, only: str, count: int) -> list:
    """The `count` most placed models whose path holds a word of `only`."""
    words = only.lower().split()
    return [m for m in library.changed() if not words or any(w in m for w in words)][:count]


def rows(library: Library, bench: Bench, models: list, png: 'Path | None'):
    """Yield a HEADER row per version of each of `models`, asked for together; write its sheet into `png`."""
    asked = [(m, library.versions(m)) for m in models]
    for version in (v for _, versions in asked for v in versions):
        bench.converted(version)
    for model, versions in asked:
        found = []
        for version in versions:
            row = (model, library.objects[model]['placed'], version.name, *measured(bench, versions[0], version))
            found.append(row)
            yield row
        if png:
            sheet(bench, versions, found).save(Path(png) / (model.replace('/', '_') + '.png'))


def measured(bench: Bench, game, version) -> tuple:
    """`version`'s columns after its name, against `game`'s."""
    try:
        shown, apart = bench.shown(version).result(), bench.difference(game, version).result()
    except ValueError as error:
        return '', '', '', '', f'did not convert: {error}'
    return shown.triangles, round(shown.detail), round(apart.outline, 3), round(apart.color, 1), apart.words()


def sheet(bench: Bench, versions: list, found: list) -> Image.Image:
    """The pictures of `versions` side by side, captioned from their rows in `found`."""
    good = [(v, row) for v, row in zip(versions, found) if row[3] != '']
    image = Image.new('RGB', (PORTRAIT * max(len(good), 1), PORTRAIT + CAPTION), (24, 24, 28))
    draw = ImageDraw.Draw(image)
    for at, (version, row) in enumerate(good):
        image.paste(bench.portrait(version, versions[0]).result(), (at * PORTRAIT, CAPTION))
        draw.text((at * PORTRAIT + 6, 4), f'{version.name[:54]}\n{row[3]:,} triangles, {row[7]}', fill=(235, 235, 235))
    return image
