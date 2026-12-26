"""The body women's outfits are fitted to: Fallout 4's own, or CBBE's zero-slider reference shape read from the
player's install (never copied into the output); and whether the body the game will draw is laid out like it.

A build takes the choice from the app settings (--mod-sources) and logs it as a question (build_inputs.asked), so
changing it makes a plugin stale without the settings file being an input.

See: docs/fork/fo4_bodies_cbbe.md#body-choice
"""

import functools
import hashlib
import json
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

from core.mod_sources import data_dirs
from fo4_import.app import settings as S
from fo4_import.app.files import key, loose_file
from fo4_import.base.ba2 import Archives
from fo4_import.base.install import game_archives
from fo4_import.face.bake import surface
from fo4_import.nif import file as nif_file
from fo4_import.nif.blocks import Reader, read_tri_shape
from fo4_import.nif.outfit import FO4_BODIES, FO4_HANDS
from fo4_import.pipeline.build_inputs import aside, asked
from fo4_import.pipeline.export_index import source_game

#: CBBE's zero-slider body in its mod folder: the base BodySlide adds a preset to.
REFERENCE = 'Tools/BodySlide/ShapeData/CBBE/CBBEBody.nif'
#: The build_inputs question: which reference NIF women's outfits are fitted to.
ASKED = "women's body"
#: The answer when CBBE is chosen but no mod source holds it.
MISSING = 'CBBE not found'
#: The app's source of an export's game (export_index.source_game).
SOURCE_OF = {'fnv': 'falloutnv', 'fo3': 'fallout3'}
#: Two bodies whose UVs differ by more than this (median, at the same points) have different skin layouts.
LAYOUT_LIMIT = 0.05
#: Fallout 4's archive holding its bodies, and how a build log line warning of a mismatch starts.
MESHES_ARCHIVE, WARNING = 'Fallout4 - Meshes.ba2', 'body warning:'


# ---------------------------------------------------------------------------
#  The files outfits are fitted with
# ---------------------------------------------------------------------------

class BodyFiles:
    """Fallout 4's archives as the player's game shows them: with body NIF `reference`, `sex`'s body is that NIF,
    and its hands and skin textures are its mod folder's where that has them."""

    def __init__(self, reference: 'Path | None' = None, sex: str = 'female'):
        """Vanilla's files, or those of `reference`'s mod (its folder holding `textures`)."""
        self.reference, self.sex = reference, sex
        self.mod = next((p for p in Path(reference).parents if (p / 'textures').is_dir()), None) if reference else None
        self.skins = tuple(f'textures\\actors\\character\\{kind}{sex}\\' for kind in ('basehuman', 'ghoul'))

    def own(self, path: str) -> 'Path | None':
        """The body mod's file for Data path `path`; None where vanilla's stands."""
        wanted = key(path)
        if self.reference and wanted == FO4_BODIES[self.sex]:
            return Path(self.reference)
        if self.mod and (wanted == FO4_HANDS[self.sex] or wanted.startswith(self.skins)):
            return loose_file([self.mod], wanted)
        return None

    def read(self, path: str) -> bytes:
        """The bytes of Data path `path`."""
        own = self.own(path)
        return own.read_bytes() if own else game_archives().read(path)

    def stamp(self, sex: str, *more: str) -> tuple:
        """SHA-1s of the mod's body, hands and paths `more` for `sex`; () for vanilla's."""
        if not self.reference or sex != self.sex:
            return ()
        return tuple(hashlib.sha1(self.read(p)).hexdigest() for p in (FO4_BODIES[sex], FO4_HANDS[sex], *more))


#: The running build's BodyFiles (use).
_CHOSEN = {'files': BodyFiles()}


def use(reference: 'Path | None') -> None:
    """Fit this build's women's outfits to body NIF `reference` (None: vanilla's)."""
    _CHOSEN['files'] = BodyFiles(reference)


def files() -> BodyFiles:
    """The running build's BodyFiles (use)."""
    return _CHOSEN['files']


# ---------------------------------------------------------------------------
#  The choice
# ---------------------------------------------------------------------------

def player_dirs(settings: dict) -> list:
    """The Data folders the game loads, the winning one first, its own last."""
    game = S.game_dir(settings, 'fallout4')
    return [*data_dirs(S.mod_sources(settings)), *([game / 'Data'] if game else [])]


def installed(settings: dict) -> 'Path | None':
    """CBBE's REFERENCE among `settings`' mods, or None."""
    return loose_file(player_dirs(settings), REFERENCE)


def answer(settings: dict, source: str) -> 'str | None':
    """The reference NIF for `source`; None: vanilla, MISSING: chosen but not found."""
    if S.female_body(settings, source) == 'vanilla':
        return None
    return str(installed(settings) or MISSING)


def ask(arg: str) -> 'str | None':
    """A logged choose() answered now (arg: [source, settings path])."""
    source, path = json.loads(arg)
    return answer(S.load(Path(path)), source)


def choose(export_dir: Path, settings_path: 'Path | None') -> list:
    """use() the body app settings `settings_path` choose for `export_dir`'s game (None: vanilla's), logged; the
    lines saying so for the build log. Exits when CBBE is chosen but not found."""
    use(None)
    if not settings_path:
        return []
    source, settings = SOURCE_OF[source_game(export_dir)], S.load(Path(settings_path))
    with aside(player_dirs(settings)):
        chosen, why = answer(settings, source), warning(settings, source)
    asked(ASKED, json.dumps([source, str(settings_path)]), chosen)
    if chosen == MISSING:
        raise SystemExit("The women's body is set to CBBE, but no mod source holds it: enable CBBE, or choose "
                         "Fallout 4's own body on the Setup screen.")
    use(chosen and Path(chosen))
    said = [f"women's outfits are fitted to CBBE: {chosen}"] if chosen else []
    return said + ([f'{WARNING} {why}'] if why else [])


# ---------------------------------------------------------------------------
#  What the game will draw
# ---------------------------------------------------------------------------

def body_surface(data: bytes) -> tuple:
    """(surface points, UV per point) of a body NIF's first BSSubIndexTriShape."""
    nif = nif_file.read(data)
    shape = read_tri_shape(Reader(next(b for k, b in nif.blocks if k == 'BSSubIndexTriShape')))
    points = np.array([v['position'] for v in shape['vertices']], float)
    uv, tris = np.array([v['uv'] for v in shape['vertices']], float), np.array(shape['triangles'])
    samples, owner, bary = surface(points, tris)
    return samples, (bary[:, :, None] * uv[tris[owner]]).sum(1)


def layout_gap(body: bytes, other: bytes) -> float:
    """The median UV distance between two body NIFs at the same points."""
    (points, uv), (near, near_uv) = body_surface(body), body_surface(other)
    return float(np.median(np.linalg.norm(uv - near_uv[cKDTree(near).query(points)[1]], axis=1)))


@functools.lru_cache(maxsize=8)
def _differs(fitted: 'str | None', drawn: Path, _changed: int, data: Path) -> bool:
    """Whether body file `drawn` (changed at `_changed`) is laid out unlike `fitted` (None: the one in game `data`);
    False when the game's archive is not there."""
    archives = None if fitted else Archives(data, MESHES_ARCHIVE)
    if archives and not archives.by_name:
        return False
    body = Path(fitted).read_bytes() if fitted else archives.read(FO4_BODIES['female'])
    return layout_gap(body, drawn.read_bytes()) > LAYOUT_LIMIT


def warning(settings: dict, source: str) -> str:
    """Why bare skin on `source`'s women's outfits will look scrambled in the player's game: the loose body that wins
    is laid out unlike the one they are fitted to; '' when it is not. A body packed in a BA2 is not seen.
    See: docs/fork/fo4_bodies_cbbe.md#body-choice
    """
    fitted, dirs = answer(settings, source), player_dirs(settings)
    if fitted == MISSING or not dirs:
        return ''
    drawn = loose_file(dirs, FO4_BODIES['female'])
    if drawn is None:
        return ("women's outfits are fitted to CBBE, but no mod gives the game CBBE's body, so their bare skin will "
                'look scrambled: build CBBE in BodySlide, or choose the vanilla body.') if fitted else ''
    if not _differs(fitted, drawn, drawn.stat().st_mtime_ns, dirs[-1]):
        return ''
    ours, fix = ('CBBE', 'enable the CBBE body') if fitted else ('the vanilla body', "choose CBBE as the women's body")
    return (f"the game will draw the women's body from {drawn.parents[4].name}, whose skin is laid out unlike {ours}, "
            f"which women's outfits are fitted to, so their bare skin will look scrambled: {fix} and rebuild.")
