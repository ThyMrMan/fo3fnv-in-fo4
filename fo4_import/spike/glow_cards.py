"""FNV's region imposters the build keeps: distant night lights, and the things that stand where they show.

FNV shows a region imposter only from inside the regions listing it, and
the converter leaves imposters out (regions.imposters) because each copies
a real object nearby. Some copy nothing. The Strip's night glow over
the Mojave and the lit windows, tubes and beams of its casinos give light,
and their base runs a script lighting them by the hour (glow_cards). A
region holding a thing it lists shows its own surroundings, not a far view
(near_imposters): the Strip's signs. Far views with nothing behind them and
scripted effects are far_imposters'. All are kept, persistent and Is Full
LOD, as Fallout4.esm's GSCraterClouds01 glow is, behind imposter_gate.

See: docs/fork/fo4_look.md#route-horizon
See: docs/fork/fo4_pipeline.md#distant-lights
"""
import functools

from fo4_import.nif.convert_static import NifFormat, material_fades
from fo4_import.nif.outfit import fnv_nif
from fo4_import.pipeline.export_index import export_file, export_records
from fo4_import.spike.far_imposters import BASES, backdrops, scripted
from fo4_import.spike.locations import inside
from fo4_import.spike.region_watch import polygons
from fo4_import.spike.regions import imposters

#: The FNV script function a light's script reads the hour with, lower case.
HOUR = 'getcurrenttime'
#: A BSShaderTextureSet's glow map slot.
GLOW_SLOT = 2


def _properties(geom) -> dict:
    """{type name: property} of an FNV shape."""
    return {type(p).__name__: p for p in geom.get_properties()}


def gives_light(geom) -> bool:
    """Whether an FNV shape shines by itself: unlit (BSShaderNoLightingProperty), or lit with a glow map."""
    props = _properties(geom)
    lit = props.get('BSShaderPPLightingProperty')
    textures = lit.texture_set.textures if lit is not None and lit.texture_set is not None else ()
    return 'BSShaderNoLightingProperty' in props or len(textures) > GLOW_SLOT and bool(textures[GLOW_SLOT])


def solid(geom) -> bool:
    """Whether an FNV shape is lit, with no alpha property or alpha controller."""
    props = _properties(geom)
    return not (props.keys() & {'BSShaderNoLightingProperty', 'NiAlphaProperty'}
                or material_fades(props.get('NiMaterialProperty')))


@functools.cache
def light_only(export_dir, model: str) -> bool:
    """Whether FNV mesh `model` gives light and keeps no solid shape: nothing of it is missed while it is off."""
    path = export_file(export_dir, 'meshes', model.replace('/', '\\').lower()) if model else None
    if path is None or not path.is_file():
        return False
    shapes = [b for b in fnv_nif(path).tree() if isinstance(b, NifFormat.NiGeometry)]
    return any(map(gives_light, shapes)) and not any(map(solid, shapes))


@functools.cache
def glow_cards(export_dir) -> frozenset:
    """FNV FormIDs of the imposter references lit by the hour (their base's script reads it) and light_only."""
    listed = imposters()
    hourly = {r['FormID'] for r in export_records(export_dir, 'SCPT') if HOUR in r.get('SCTX', '').lower()}
    models = {int(r['FormID'], 16): r.get('Model.MODL', '') for sig in BASES for r in export_records(export_dir, sig)
              if r.get('SCRI') in hourly}
    return frozenset(int(r['FormID'], 16) for r in export_records(export_dir, 'REFR')
                     if int(r['FormID'], 16) in listed and light_only(export_dir, models.get(int(r['NAME'], 16), '')))


@functools.cache
def near_imposters(export_dir) -> frozenset:
    """FNV FormIDs of the imposter references of each region that a reference it lists stands in.
    See: docs/fork/fo4_pipeline.md#near-imposters
    """
    listed = imposters()
    areas = {int(r['FormID'], 16): (r.get('WNAM.Worldspace'), polygons(r)) for r in export_records(export_dir, 'REGN')}
    near = set()
    for ref in export_records(export_dir, 'REFR'):
        for region in listed.get(int(ref['FormID'], 16), ()):
            world, polys = areas[region]
            if ref.get('ParentWRLD') == world and any(
                    inside(poly, float(ref['PosX']), float(ref['PosY'])) for poly in polys):
                near.add(region)
    return frozenset(ref for ref, regions in listed.items() if regions & near)


@functools.cache
def unshadowed_bases(export_dir) -> frozenset:
    """FNV FormIDs of the bases kept_imposters() place; their meshes cast none.
    See: docs/fork/fo4_pipeline.md#far-shadows
    """
    kept = kept_imposters(export_dir)
    return frozenset(int(r['NAME'], 16) for r in export_records(export_dir, 'REFR') if int(r['FormID'], 16) in kept)


def kept_imposters(export_dir) -> frozenset:
    """FNV FormIDs of the imposter references the build places, behind imposter_gate."""
    return glow_cards(export_dir) | near_imposters(export_dir) | backdrops(export_dir) | scripted(export_dir)
