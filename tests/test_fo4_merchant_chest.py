"""SetMerchantContainer: the converted call, TES4Polyfill's way to it and F3NV.dll's part.

See: docs/fork/fo4_pipeline.md#merchant-chests
"""

import re
from pathlib import Path

import pytest

from script_convert.converter import ScriptConverter
from script_convert.cross_ref import CrossRefGraph
from script_convert.record_names import PLUGINS_ENV
from script_convert.target import FALLOUT4, TARGET_ENV

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = ROOT / 'fo4_runtime/fo4_condition'
POLYFILL = (ROOT / 'script_convert/static_scripts/fallout4/overrides/TES4Polyfill.psc').read_text(encoding='utf-8')


@pytest.fixture
def converted(monkeypatch):
    """The converted text of a script with one GameMode line; DrugsRef is a placed chest."""
    monkeypatch.setenv(TARGET_ENV, FALLOUT4)
    monkeypatch.setenv(PLUGINS_ENV, 'Fallout3.esm')
    xref = CrossRefGraph()
    xref.edid_to_formid['drugsref'], xref.formid_to_edid['000BE3DA'] = '000BE3DA', 'DrugsRef'
    xref.record_type['000BE3DA'] = 'REFR'

    def convert(line: str, extends: str) -> str:
        """`line` in a script that extends `extends`."""
        source = f'scn T\nref rTrader\nbegin GameMode\n{line}\nend\n'
        return ScriptConverter(xref).convert_standalone('T', source, extends, 'T')
    return convert


@pytest.mark.parametrize(('line', 'extends', 'want'), [
    ('SetMerchantContainer DrugsRef', 'Actor', 'TES4Polyfill.SetMerchantChest(Self, DrugsRef)'),
    ('rTrader.SetMerchantContainer DrugsRef', 'Quest', 'TES4Polyfill.SetMerchantChest(rTrader, DrugsRef)'),
])
def test_a_vendor_is_given_the_chest(converted, line, extends, want):
    """The vendor is the named reference or the script's own."""
    text = converted(line, extends)
    assert want in text and 'TODO' not in text
    assert re.search(r'^ObjectReference Property DrugsRef Auto', text, re.M | re.I)


def test_only_an_actor_is_given_a_chest():
    """Nothing is called for a non-actor or a missing chest."""
    body = POLYFILL.split('Function SetMerchantChest(')[1].split('EndFunction')[0]
    assert body.index('If vendor && akChest') < body.index('F3NV_Extender.SetMerchantChest(vendor, akChest)')


def test_the_dll_keeps_the_chests_in_the_save():
    """Fallout 4 saves no faction's chest: the co-save's three callbacks run ours, under a chunk of its own."""
    text = (RUNTIME / 'auxvar.cpp').read_text(encoding='utf-8')
    assert 'RevertMerchantChests();' in text
    assert 'SaveMerchantChests(ser, CHUNK_CHESTS, SERIAL_VERSION);' in text
    assert re.search(r'type == CHUNK_CHESTS\)\s+LoadMerchantChests\(ser, length\);', text)
    chunks = re.findall(r"CHUNK_\w+ = '(\w{4})'", text)
    assert len(chunks) == len(set(chunks))


def test_every_chest_a_vendor_sold_from_restocks():
    """The weekday restock takes the chests scripts gave too."""
    text = (RUNTIME / 'barter.cpp').read_text(encoding='utf-8')
    assert 'for (TESObjectREFR *chest : ChestsUsed(faction))' in text
