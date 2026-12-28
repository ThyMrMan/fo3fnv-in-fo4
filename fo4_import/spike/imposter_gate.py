"""FNV's kept region imposters shown only where FNV shows them: while the player stands in a region whose
imposter list (REGN RDAT type 8, RDID) names them.

The build places them (glow_cards.kept_imposters) starting disabled. Cards listed by the same regions form a group;
each group gets a player ability of F3NV_ImposterGate script effects: one enables the group while a region's
watch global (region_watch) is 1, another disables it while all are 0. Lights lit by the hour
(glow_cards.glow_cards) group apart, enabled only at night, as their own script cannot run unloaded; the rest
show day and night. A card with an enable parent is written without it, since FO4 ignores Enable
on such a reference: the script of its group's Show effect shows it only while the parent is in the state that shows
it (no ability of Fallout4.esm runs a condition on a placed reference). A start-game quest's player alias gives the
abilities (ALSP), and a second quest (F3NV_PlayerAbilities) gives an older save those added since.

See: docs/fork/fo4_look.md#route-horizon
"""

import collections

from fo4_import.base.imposters import imposters
from fo4_import.base.source import plugin_stem
from fo4_import.base.support_records import pack_script_quest
from fo4_import.base.vmad import object_scripts, quest_fragments
from fo4_import.spike import conditions as C
from fo4_import.spike import records as R
from fo4_import.spike.consumable_effects import effect_pair
from fo4_import.spike.glow_cards import glow_cards
from fo4_import.spike.placement import disabled_at_start, enable_parent
from fo4_import.spike.script import fo4_forms
from fo4_import.spike.script_effects import CONSTANT, DELIVERY

#: own_formid site of the gate quest (key: 'quest'); the effect script; the player.
SITE, SCRIPT, PLAYER = 'FNV imposter gate', 'F3NV_ImposterGate', 0x14
#: The script (a second quest, key: 'catch up') giving a running save the abilities its alias never got.
CATCH_UP = 'F3NV_PlayerAbilities'
#: CTDA type flags: OR with the next; FO4's GetGlobalValue.
OR_NEXT, GLOBAL_VALUE = C.OR_NEXT, C.FO4.index('GetGlobalValue')
#: CTDA compare operators: >, >=, <, <=.
GREATER, AT_LEAST, LESS, AT_MOST = 0x40, 0x60, 0x80, 0xA0
#: Lucky38LightScript's night: lit after 20:00 and before 06:00.
DUSK, DAWN = 20.0, 6.0


def shown_while(globs: list, show: bool) -> bytes:
    """CTDAs: some of `globs` is 1 (`show`), else every one is 0."""
    if show:
        return b''.join(R.pack_ctda(OR_NEXT if i < len(globs) - 1 else 0, 1.0, GLOBAL_VALUE, g)
                        for i, g in enumerate(globs))
    return b''.join(R.pack_ctda(0, 0.0, GLOBAL_VALUE, g) for g in globs)


def by_hour(hour: int, night: bool) -> bytes:
    """CTDAs on GameHour `hour`: after DUSK or before DAWN (`night`), else between."""
    if night:
        return R.pack_ctda(GREATER | OR_NEXT, DUSK, GLOBAL_VALUE, hour) + R.pack_ctda(LESS, DAWN, GLOBAL_VALUE, hour)
    return R.pack_ctda(AT_MOST, DUSK, GLOBAL_VALUE, hour) + R.pack_ctda(AT_LEAST, DAWN, GLOBAL_VALUE, hour)


class ImposterGate:
    """The region imposters a build places, and their abilities and quest."""

    def __init__(self, builder):
        """For `builder` (spike.cell.CellBuilder), with no card placed."""
        self.builder, self.placed = builder, {}

    def add(self, fnv: int, fid: int) -> None:
        """Note imposter `fnv`, placed as `fid`."""
        self.placed[fnv] = fid

    def write(self) -> None:
        """The abilities and the player quest; nothing without a card. Before region_watch.write, as it names the
        regions' globals."""
        if not self.placed:
            return
        regions, hourly = imposters(), glow_cards(self.builder.export_dir)
        groups = collections.defaultdict(list)
        for fnv, fid in sorted(self.placed.items()):
            groups[regions[fnv], enable_parent(fnv), fnv in hourly].append((fnv, fid))
        ordered = sorted(groups.items(), key=lambda group: (sorted(group[0][0]), *group[0][1:]))
        spells = [s for s in (self._ability(*key, *zip(*cards)) for key, cards in ordered) if s]
        if not spells:
            return
        quest, plugin = self.builder.writer.own_formid(SITE, 'quest'), plugin_stem(self.builder.export_dir)
        self.builder.writer.add_record('QUST', R.pack_qust(quest, f'FNV_ImposterGate_{plugin}', '', 0, [], 'Player',
                                                           PLAYER, spells=tuple(spells)))
        self._catch_up(spells)
        self.builder.scripts.used.append(SCRIPT)
        self.builder.counts['imposter gate groups'] = len(spells)

    def _catch_up(self, spells: list) -> None:
        """The quest giving `spells` to a save whose alias filled before they were built.
        See: docs/fork/fo4_pipeline.md#alias-abilities
        """
        vmad = quest_fragments('', [], scripts=[(CATCH_UP, {}, {'Abilities': ('objects', spells)})])
        quest = self.builder.writer.own_formid(SITE, 'catch up')
        self.builder.writer.add_record('QUST', pack_script_quest(
            quest, f'FNV_ImposterAbilities_{plugin_stem(self.builder.export_dir)}', vmad))
        self.builder.scripts.used.append(CATCH_UP)

    def _ability(self, regions: frozenset, parent: tuple, hourly: bool, fnv: tuple, cards: tuple) -> 'int | None':
        """The ability showing `cards` (FNV refs `fnv`, enable_parent `parent`) while the player is in one of FNV
        `regions`, `hourly` ones at night only, hiding them elsewhere or while the parent does; None (counted: they
        stay hidden) when no region has polygons to watch, or an unbuilt parent hides them."""
        watch, effects = self.builder.region_watch, self.builder.scripts.effects
        globs = [g for g in (watch.global_of(r) for r in sorted(regions)) if g]
        if not globs:
            self.builder.counts['imposter group never shown (no region polygons)'] += 1
            return None
        switch = self.builder.ref_ids.get(f'{parent[0]:08X}', 0) if parent[0] else 0
        if parent[0] and not switch and disabled_at_start(fnv[0]):
            self.builder.counts['imposter group never shown (its enable parent is not built)'] += 1
            return None
        key, hour = '_'.join(f'{r:06X}' for r in sorted(regions)), fo4_forms()['GlobalVariable']['GameHour']
        key += f'_{parent[0]:06X}_{parent[1]}' if parent[0] else ''
        key += '' if hourly else '_Always'
        pairs, night = b'', by_hour(hour, True) if hourly else b''
        day = (('Day', False, by_hour(hour, False)),) if hourly else ()
        for name, show, ctdas in (('Show', True, shown_while(globs, True) + night),
                                  ('Hide', False, shown_while(globs, False)), *day):
            follow = ({'EnableParent': switch}, {'Opposite': ('bool', bool(parent[1]))}) if switch and show else ({}, {})
            vmad = object_scripts([(SCRIPT, follow[0], {'Cards': ('objects', list(cards)), 'Show': ('bool', show),
                                                        **follow[1]})])
            effect = effects.vmad_effect(f'FNV_ImposterGate_{key}_{name}', vmad, DELIVERY['Self'], CONSTANT)
            pairs += effect_pair(effect, 0.0, 0, 0) + ctdas
        return effects.ability(f'FNV_ImposterGate_{key}', pairs)
