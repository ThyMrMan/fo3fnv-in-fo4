"""FNV's distant night lights: region imposters that are only light, kept and drawn from afar.

FNV shows a region imposter only from inside the regions listing it, and
the converter leaves imposters out (regions.imposters) because each copies
a real object nearby. The Strip's night glow over the Mojave and the lit
windows, tubes and beams of its casinos copy nothing: their meshes give
light and their base runs a script lighting them by the hour. Those
references are kept, persistent and Is Full LOD, as Fallout4.esm's
GSCraterClouds01 glow is.

See: docs/fork/fo4_look.md#route-horizon
See: docs/fork/fo4_pipeline.md#distant-lights
"""
import functools

from fo4_import.nif.convert_static import NifFormat, material_fades
from fo4_import.nif.outfit import fnv_nif
from fo4_import.pipeline.export_index import export_file, export_records
from fo4_import.spike.regions import imposters

#: Base record types an imposter reference places.
BASES = ('STAT', 'ACTI', 'MSTT')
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
