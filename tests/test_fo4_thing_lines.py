"""A line a thing says, and one said as someone else: F3NV.dll's update and TES4Polyfill.SayWhenFree.

See: docs/fork/fo4_pipeline.md#thing-lines
"""

import re
from pathlib import Path

from fo4_import.spike.script_facts import facts

ROOT = Path(__file__).parents[1]
PLUGIN = ROOT / 'fo4_runtime/fo4_condition'
POLYFILL = ROOT / 'script_convert/static_scripts/fallout4/overrides/TES4Polyfill.psc'


def test_the_plugin_carries_a_things_line():
    """thing_lines.cpp is built, hooked, and reset as a save loads."""
    plugin = (PLUGIN / 'plugin.cpp').read_text(encoding='utf-8')
    assert ' thing_lines.cpp ' in (PLUGIN / 'build.bat').read_text(encoding='utf-8')
    assert 'HookThingLines(g_tasks);' in plugin
    assert plugin.index('kMessage_PreLoadGame') < plugin.index('ResetThingLines();') < plugin.index('kMessage_NewGame')


def test_a_topic_said_as_someone_else_is_collected():
    """The importer reads the topic of a SayWhenFree naming a voice."""
    assert facts('  TES4Polyfill.SayWhenFree(Self, MuseumTB01, None, AbrahamRef, True)').said == ['museumtb01']


def test_an_unloaded_actor_speaks_through_a_marker():
    """SayWhenFree hands an unloaded actor's line to a marker, and the voice gets the target link its lines test."""
    text = POLYFILL.read_text(encoding='utf-8')
    say = text[text.index('Function SayWhenFree('):]
    say = say[:say.index('EndFunction')]
    assert say.index('!akSpeaker.Is3DLoaded()') < say.index('akVoice = akSpeaker') < say.index('PlaceAtMe(')
    ask = text[text.index('Function _AskSay('):]
    ask = ask[:ask.index('EndFunction')]
    assert re.search(r'voice\.SetLinkedRef\(akTarget, sayTarget\)\s+akSpeaker\.Say\(akTopic, voice, abInHead, akTarget\)', ask)
