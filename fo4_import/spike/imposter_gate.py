"""FNV's kept region imposters shown only where FNV shows them: while the player stands in a region whose
imposter list (REGN RDAT type 8, RDID) names them.

The build places them (glow_cards.kept_imposters) starting disabled. Cards listed by the same regions form a group;
each group gets a player ability of F3NV_ImposterGate script effects: one enables the group while a region's
watch global (region_watch) is 1, another disables it while all are 0. Lights lit by the hour
(glow_cards.glow_cards) group apart, enabled only at night, as their own script cannot run unloaded; the rest
show day and night. A card with an enable parent is written without it, since FO4 ignores Enable
on such a reference: the script of its group's Show effect shows it only while the parent is in the state that shows
it (no ability of Fallout4.esm runs a condition on a placed reference). A start-game quest's player alias gives the
abilities (ALSP), and a second quest (F3NV_PlayerAbilities) gives an older save those added since. A mod
changing a master's lists moves the master's cards: its own abilities take them, and it overrides the master's
effects with the cards left.

See: docs/fork/fo4_look.md#route-horizon
"""

import collections
import re
import struct

from fo4_import.base.dangling_scripts import object_offsets
from fo4_import.base.imposters import imposters
from fo4_import.base.master_overrides import of_type
from fo4_import.base.source import plugin_stem
from fo4_import.base.support_records import pack_script_quest
from fo4_import.base.vmad import object_scripts, quest_fragments
from fo4_import.pipeline.build_inputs import MASTERS
from fo4_import.spike import conditions as C
from fo4_import.spike import records as R
from fo4_import.spike.consumable_effects import effect_pair
from fo4_import.spike.glow_cards import glow_cards
from fo4_import.spike.placement import disabled_at_start, enable_parent
from fo4_import.spike.script import fo4_forms
from fo4_import.spike.script_effects import CONSTANT, DELIVERY
from record_convert.base.plugin_reader import subrecords, zstr

#: own_formid site of the gate quest (key: 'quest'); the effect script; the player.
SITE, SCRIPT, PLAYER = 'FNV imposter gate', 'F3NV_ImposterGate', 0x14
#: The script (a second quest, key: 'catch up') giving a running save the abilities its alias never got.
CATCH_UP = 'F3NV_PlayerAbilities'
#: The EditorID of a group's Hide effect, whose script holds its cards and no other object.
HIDES = re.compile('FNV_ImposterGate_(.+)_HideEffect')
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
        """The abilities and the player quest, over this build's cards and its masters': only the groups that differ
        from the masters' own. Before region_watch.write, as it names the regions' globals.
        See: docs/fork/fo4_look.md#widened-lists
        """
        before = imposters(1)
        regions = {**before, **imposters()}
        if not self.placed and all(regions[fnv] == listed for fnv, listed in before.items()):
            return
        held, names = self._masters(before)
        old, new = self._groups(held, before), self._groups({**held, **self.placed}, regions)
        spells = []
        for group in sorted(old.keys() | new.keys(), key=lambda group: (sorted(group[0]), *group[1:])):
            cards, had = new.get(group, []), old.get(group, [])
            if cards != had:
                spells.append(self._ability(group, cards, names.get(frozenset(fid for _, fid in had))))
        self._give([s for s in spells if s and s >> 24 == self.builder.writer.own_index])

    def _groups(self, cards: dict, regions: dict) -> dict:
        """{(regions, enable_parent, lit by the hour): [(FNV ref, FO4 ref)]} of `cards`, listed as in `regions`."""
        hourly, groups = glow_cards(self.builder.export_dir), collections.defaultdict(list)
        for fnv, fid in sorted(cards.items()):
            groups[regions[fnv], enable_parent(fnv), fnv in hourly].append((fnv, fid))
        return groups

    def _masters(self, before: dict) -> tuple:
        """({FNV ref: FO4 ref} of the cards of `before` the built masters gate, {a group's FO4 refs: its name})."""
        names, ids = {}, self.builder.ids
        for fid, (_, body) in of_type(self.builder.built, b'MGEF', self.builder.masters).items() if before else ():
            subs = dict(subrecords(body))
            gate = HIDES.fullmatch(zstr(subs.get(b'EDID', b'')))
            if gate:
                MASTERS.record(fid, b'MGEF', body)
                vmad = subs[b'VMAD']
                names[frozenset(struct.unpack_from('<I', vmad, at)[0] for at in object_offsets(b'MGEF', vmad))] = gate[1]
        gated = frozenset().union(*names)
        return {fnv: fid for fnv, fid in ((fnv, ids.held(fnv)) for fnv in before) if fid in gated}, names

    def _give(self, spells: list) -> None:
        """The quest whose player alias has this plugin's own `spells`, and the one for older saves."""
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

    def _placed_ref(self, fnv: int) -> int:
        """FNV reference `fnv` in FO4, this build's or a built master's; 0 for none."""
        theirs = self.builder.ids.held(fnv) if self.builder.in_masters else None
        return self.builder.ref_ids.get(f'{fnv:08X}') or (theirs if theirs in (self.builder.in_masters or ()) else 0)

    def _ability(self, group: tuple, cards: list, name: 'str | None' = None) -> 'int | None':
        """The ability of `group` (_groups) showing `cards` while the player is in one of its regions, the hourly
        ones at night only, hiding them elsewhere or while their enable parent does; a master's own when it names
        it `name`. None (counted: they stay hidden) when no region has polygons to watch, or an unbuilt parent
        hides them."""
        regions, parent, hourly = group
        watch, effects = self.builder.region_watch, self.builder.scripts.effects
        globs = [g for g in (watch.global_of(r) for r in sorted(regions)) if g]
        if not globs:
            self.builder.counts['imposter group never shown (no region polygons)'] += 1
            return None
        switch = self._placed_ref(parent[0]) if parent[0] else 0
        if parent[0] and not switch and any(disabled_at_start(fnv) for fnv, _ in cards[:1]):
            self.builder.counts['imposter group never shown (its enable parent is not built)'] += 1
            return None
        key, hour = '_'.join(f'{r:06X}' for r in sorted(regions)), fo4_forms()['GlobalVariable']['GameHour']
        key += f'_{parent[0]:06X}_{parent[1]}' if parent[0] else ''
        key = name or key + ('' if hourly else '_Always')
        pairs, night = b'', by_hour(hour, True) if hourly else b''
        day = (('Day', False, by_hour(hour, False)),) if hourly else ()
        for part, show, ctdas in (('Show', True, shown_while(globs, True) + night),
                                  ('Hide', False, shown_while(globs, False)), *day):
            follow = ({'EnableParent': switch}, {'Opposite': ('bool', bool(parent[1]))}) if switch and show else ({}, {})
            vmad = object_scripts([(SCRIPT, follow[0], {'Cards': ('objects', [fid for _, fid in cards]), 'Show': ('bool', show),
                                                        **follow[1]})])
            effect = effects.vmad_effect(f'FNV_ImposterGate_{key}_{part}', vmad, DELIVERY['Self'], CONSTANT)
            self.builder.held.add(effect)
            pairs += effect_pair(effect, 0.0, 0, 0) + ctdas
        return effects.ability(f'FNV_ImposterGate_{key}', pairs)
