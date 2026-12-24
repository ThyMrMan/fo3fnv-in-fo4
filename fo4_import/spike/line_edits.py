"""A plugin's edits of its masters' lines, put on the masters' own INFOs.

A mod that rewords a master's line overrides one record in FO3/FNV, and the last plugin loaded wins. Our build makes
that line into one INFO per place it is said (an answer, a scene's step, a bark topic, a radio program), all keyed in
the master's ledger by the line and the place. So each edited line changes each of those INFOs: the master's record
is taken as built, and only what the edit changes is replaced (the texts, the conditions, the result script, the
flags, the prompt, where the talk goes on). Everything the master's build put there for its own scenes stays.
A line the mod deletes stays as the master's with a condition that never passes (NEVER), as Fallout4.esm's own DLC
delete no INFO; a mod restoring it takes that off.

What changed is judged by converting the line twice, as its masters hold it and as the plugin does. A part that
converts the same is left alone, so an edit FO4 has no place for writes nothing.

See: docs/fork/fo4_plugin_layout.md#mod-edits
"""

import collections
import re
import struct

from fo4_import.base import quest_tree
from fo4_import.base.ledger import ID
from fo4_import.base.master_overrides import built_bytes, master_records
from fo4_import.base.text_encoding import utf8
from fo4_import.base.vmad import Unsupported, info_with, object_scripts
from fo4_import.base.writer import GRP_QUEST_CHILDREN, GRP_TOPIC_CHILDREN, pack_fo4_record
from fo4_import.pipeline.export_index import DELETED, export_masters, own_records
from fo4_import.pipeline.export_index import master_records as exported
from fo4_import.spike import records as R
from fo4_import.spike.conditions import FO4
from fo4_import.spike.conversation import GOODBYE, part
from fo4_import.spike.npcs import MADE_SITE
from fo4_import.spike.quest import LISTENER_ALIAS, SPEAKER_ALIAS
from fo4_import.spike.say_topics import MANAGED, PARTS, masters_own, raws, with_conditions, with_quest
from record_convert.base.plugin_reader import subrecords
from record_convert.base.writer import pack_subrecord

#: A line's ledger key: the line, its part, the topic or challenge line it is copied for, its place.
LINE_KEY = re.compile(r'INFO ([0-9A-F]{8}) (\d+)(?: via ([0-9A-F]{8}))?(?: at (.*))?$')
#: A menu option's ledger key, ending in the FNV topic it offers.
OPTION_KEY = re.compile(r'INFO option .* ([0-9A-F]{8})$')
#: The places whose line leads the player's talk on: an answer, a scene's step, a greeting, a talk.
LEADS = re.compile(r"answer|\('(?:line|part)'|\S+ (?:greeting$|talk )")
#: An INFO's subrecords by part: the responses, the conditions, the scene it starts.
RESPONSES = frozenset({b'TRDA', b'NAM1', b'NAM2', b'NAM3', b'NAM4', b'SNAM', b'LNAM'})
CONDITIONS, SCENE = frozenset({b'CTDA', b'CIS1', b'CIS2'}), frozenset({b'TSCE', b'INTV', b'ALFA'})
#: The FNV fields that decide what follows a line, its Goodbye flag aside, and those of its result scripts.
FOLLOWS, RESULTS = ('FollowUp', 'Choice', 'ResponseCount'), ('ResultScript', 'AddTopic[')
SCENE_FLAGS = R.INFO_START_ON_END | R.INFO_END_SCENE
#: The condition of a line the plugin deletes: GetRandomPercent < 0.
NEVER = subrecords(R.pack_ctda(0x80, 0.0, FO4.index('GetRandomPercent')))


class LineEdits:
    """The edited lines of one dependent build, and the masters' INFOs saying them."""

    def __init__(self, builder, say):
        """`edits` {FNV line: (as its masters last held it, as the plugin does)}, each with its quest's conditions;
        `gone`: the masters' lines the plugin deletes."""
        self.builder, self.say, self.records, self.homes, self.made = builder, say, {}, {}, frozenset()
        theirs = living(builder.export_dir) if builder.built else {}
        self.gone = {rec['FormID'].upper() for rec in own_records(builder.export_dir, 'INFO') if deleted(rec)} & theirs.keys()
        self.edits = {fid: (theirs[fid], rec) for fid, rec in say.lines.items() if fid in theirs}

    def tested(self) -> list:
        """The lines whose conditions the build must map: both versions of each edit, and the masters' lines a line of
        the plugin goes on to, by itself or as answers no master makes."""
        after, offered = ({fid for rec in self.say.lines.values() for fid in _listed(rec, key)}
                          for key in ('FollowUp', 'Choice'))
        made = self.builder.writer.from_master
        offered = {dial for dial in offered if self.edits and made(MADE_SITE, f'DIAL answer {dial}') is None}
        return [rec for pair in self.edits.values() for rec in pair] + [
            rec for rec in self.say.outside if rec['FormID'].upper() in after or rec['ParentDIAL'].upper() in offered]

    def plan(self, talks, form_map: dict) -> None:
        """`records` {INFO: its record as the plugin edits it}; the scenes an edited line leads to are built by `talks`
        (the shared steps' Conversations), so this runs before its quest is written."""
        prompts = self._prompts()
        found = self._places(prompts)
        self.made = frozenset(fid for fid, (line, _, _) in found.items() if line)
        held = master_records(self.builder.built, {fid: b'INFO' for fid in found}, self.builder.masters)
        counts = self.builder.counts
        self.homes = homes(self.builder, frozenset(held)) if held else {}
        for fid in sorted(held):
            subs = subrecords(held[fid][1])
            line, place, option = found[fid]
            merged = _reworded(subs, prompts.get(option, {})) if option else Merge(
                self, talks, form_map, self.homes[fid][1]).of(subs, line, place)
            if merged != subs:
                body = b''.join(pack_subrecord(tag.decode('latin-1'), data) for tag, data in merged)
                self.records[fid] = pack_fo4_record('INFO', fid, held[fid][0], body)
            counts['master options reworded' if option and merged != subs else 'master lines edited' if merged != subs
                   else 'master lines whose edit changes nothing here'] += 1

    def _places(self, topics: dict) -> dict:
        """{INFO: (its line key's match, its place, None)} of the masters' INFOs saying an edited line, as the last to
        load numbers them; {INFO: (None, '', topic)} of their options on one of `topics` (_prompts)."""
        masters, out = self.builder.writer.master_ledgers, {}
        for index, ledger in sorted(masters.ledgers.items()):
            for text, oid in ledger.sites.get((ID, MADE_SITE), {}).items():
                fid = index << 24 | oid
                if not text.startswith(("'INFO ", '"INFO ')) or fid not in self.builder.in_masters:
                    continue
                key = masters.given(index, text[1:-1])
                line, option = LINE_KEY.match(key), OPTION_KEY.match(key)
                if line and not (self.edits.keys() | self.gone).isdisjoint((line[1], line[3])):
                    out[fid] = line, line[4] or '', None
                elif option and option[1] in topics:
                    out[fid] = None, '', option[1]
        return out

    def _prompts(self) -> dict:
        """{FNV topic: {prompt a master shows: the plugin's}} of the prompts and topic names the plugin changes."""
        out, dials = collections.defaultdict(dict), masters_own(self.builder.export_dir, 'DIAL') if self.edits else {}
        for fid, rec in self.say.dials.items():
            old = dials.get(fid.upper(), {}).get('FULL')
            if old and rec.get('FULL') and rec['FULL'] != old:
                out[fid.upper()][R.shown(old)] = R.shown(rec['FULL'])
        for old, new in self.edits.values():
            before, after = self.prompts(old, new, dials)
            if before and after and before != after:
                out[old['ParentDIAL'].upper()][before] = after
        return out

    def prompts(self, old: dict, new: dict, dials: 'dict | None' = None) -> tuple:
        """The prompts of a line `old` and as edited, `new`: its own, or its topic's."""
        name = self.say.dials.get(new['ParentDIAL'], {}).get('FULL', '')
        was = (dials or {}).get(old['ParentDIAL'].upper(), {}).get('FULL', name)
        return tuple(R.shown(text) if text else '' for text in (old.get('Prompt') or was, new.get('Prompt') or name))

    def apply(self) -> set:
        """Put `records` in the writer's quests, under the masters' quests and topics, in place of what the build made
        for those lines; the FormIDs written (master_overrides then keeps them)."""
        if not self.made:
            return set()
        by_quest = collections.defaultdict(lambda: collections.defaultdict(list))
        for fid, record in sorted(self.records.items()):
            quest, topic = self.homes[fid]
            by_quest[quest][topic].append(record)
        heads = {**{quest: b'QUST' for quest in by_quest}, **{t: b'DIAL' for topics in by_quest.values() for t in topics}}
        found = master_records(self.builder.built, heads, self.builder.masters)
        heads = {fid: pack_fo4_record(heads[fid].decode(), fid, *kept) for fid, kept in found.items()}
        own = self.builder.writer

        def patched(blob: bytes) -> bytes:
            """Quest `blob` without the build's own copies, with the edited lines."""
            topics = by_quest.pop(struct.unpack_from('<I', blob, 12)[0], {})
            return quest_tree.with_infos(quest_tree.without(blob, self.made), topics, heads)
        own.patch_records('QUST', patched)
        for quest, topics in sorted(by_quest.items()):
            own.add_record('QUST', quest_tree.with_infos(heads[quest], topics, heads))
        return set(self.records)


class Merge:
    """One master's INFO of an edited line, given what the edit changes."""

    def __init__(self, edits: LineEdits, talks, form_map: dict, topic: int):
        """`topic`: the INFO's own."""
        self.edits, self.say, self.talks, self.form_map, self.topic = edits, edits.say, talks, form_map, topic

    def of(self, subs: list, line, place: str) -> list:
        """INFO `subs` ([(tag, data)]) of ledger key `line` (LINE_KEY) at `place`, edited: a deleted line, or a failure
        copy of a deleted challenge line, never said."""
        subs = [s for s in subs if s != NEVER[0]]
        if not self.edits.gone.isdisjoint((line[1], line[3])):
            return _spliced(subs, [], NEVER, 0)
        pair = self.edits.edits.get(line[1])
        if pair is None:
            return self._conditions(subs, *self.edits.edits[line[3]])
        number = int(line[2])
        old, new = (part(rec, number) if number <= _parts(rec) else None for rec in pair)
        if old is None or new is None:
            return subs
        subs = self._conditions(subs, old, new) if number == 1 else subs
        subs = self._said(subs, old, new)
        subs = _suffixed(subs, *self.edits.prompts(old, new))
        return self._led(subs, new, *pair) if LEADS.match(place) else subs

    def _conditions(self, subs: list, old: dict, new: dict) -> list:
        """`subs` with line `old`'s conditions as `new`'s: its own, then those closing them (Said.tail)."""
        for where in ({}, {'linked': self.say.say_target}, {'target': LISTENER_ALIAS}, {'target': SPEAKER_ALIAS}):
            before, after = (self.say.converted(rec, self.form_map, True, **where) for rec in (old, new))
            if before is None or after is None:
                break
            changed = _spliced(subs, _tests(before.conditions), _tests(after.conditions), 0)
            if changed is not None:
                closed = _spliced(changed, _tests(before.tail), _tests(after.tail), None)
                return changed if closed is None else closed
        self.edits.builder.counts['master line conditions left as they are (not matched or not converted)'] += 1
        return subs

    def _said(self, subs: list, old: dict, new: dict) -> list:
        """`subs` with the responses, flags and scripts of `new` where they differ from `old`'s."""
        plain = [with_conditions(rec, []) for rec in (old, new)]
        before, after = (self.say.converted(rec, self.form_map, True) for rec in plain)
        notes = next((data.rstrip(b'\0').decode('utf-8') for tag, data in subs if tag == b'NAM2'), '')
        texts = [[s for s in subrecords(R.pack_info(0, 0, said.lines, notes=notes, idles=said.idles)[24:])
                  if s[0] in RESPONSES] for said in (before, after)]
        if texts[0] != texts[1]:
            subs = _block(subs, RESPONSES, texts[1])
        if before.flags != after.flags:
            subs = _flagged(subs, before.flags, after.flags)
        ran = any(old.get(k) != new.get(k) for k in _results(old) + _results(new))
        if ran or before.scripts != after.scripts:
            subs = self._scripted(subs, new, after, ran)
        return subs

    def _scripted(self, subs: list, new: dict, said, ran: bool) -> list:
        """`subs` with `new`'s helper scripts (`said`) for the ones a line manages, and its fragments when `ran`."""
        runs = ran and any(new.get(k) for k in _results(new))
        ours = self.say.vmad(new, list(said.scripts)) if runs else object_scripts(list(said.scripts))
        kept = next((data for tag, data in subs if tag == b'VMAD'), b'')
        try:
            vmad = info_with(kept, ours, MANAGED, ran)
        except Unsupported:
            self.edits.builder.counts['master line scripts replaced whole (property not read)'] += 1
            vmad = ours or kept
        rest = [s for s in subs if s[0] != b'VMAD']
        return ([(b'VMAD', vmad)] if vmad else []) + rest

    def _led(self, subs: list, new: dict, before: dict, after: dict) -> list:
        """`subs` leading where the edited line (whole: `after`, was `before`) goes, when that changed."""
        if _way(before) == _way(after):
            return subs
        flags, scene = self.talks.leads(new, self.topic)
        flags |= self.say.converted(with_conditions(new, []), self.form_map, True).flags & SCENE_FLAGS
        subs = _flagged(subs, SCENE_FLAGS, flags)
        leads = subrecords(R.pack_info(0, 0, (), scene=scene[0], phase=scene[1], phase_index=scene[2],
                                       forced_alias=SPEAKER_ALIAS)[24:]) if scene else []
        name = scene[1] if scene else ''
        out = [(tag, name.encode() + b'\0') if tag == b'NAM0' else (tag, data) for tag, data in subs if tag not in SCENE]
        at = next(i for i, (tag, _) in enumerate(out) if tag in (b'TIQS', b'ANAM', b'NAM0'))
        return out[:at] + [s for s in leads if s[0] in SCENE] + out[at:]


def homes(builder, fids: frozenset) -> dict:
    """{INFO: (quest, topic)} of the masters' INFOs `fids`, where the first master holds each."""
    out = {}
    for path in builder.built:
        for rec, stack in quest_tree.held(built_bytes(path, builder.masters), b'INFO'):
            if rec.form_id in fids:
                out.setdefault(rec.form_id, (stack.of_type(GRP_QUEST_CHILDREN).label_fid,
                                             stack.of_type(GRP_TOPIC_CHILDREN).label_fid))
    return out


def deleted(rec: dict) -> bool:
    """Whether export record `rec` deletes a master's."""
    return bool(int(rec.get('RecordFlags', 0) or 0) & DELETED)


def living(export_dir) -> dict:
    """{FNV line: as the last master not deleting it holds it}, with its quest's conditions as that master, and
    those before it, had them: what the masters' builds made the line of."""
    quests, out = {}, {}
    for folder in export_masters(str(export_dir)):
        quests.update({r['FormID'].upper(): raws(r) for r in exported(str(export_dir), folder, 'QUST')})
        out.update({r['FormID'].upper(): with_quest(r, quests.get(r.get('QSTI.Quest', '').upper(), []))
                    for r in exported(str(export_dir), folder, 'INFO') if not deleted(r)})
    return out


def _listed(rec: dict, key: str) -> list:
    """FNV line `rec`'s Key[i] FormIDs, upper case."""
    return [rec[f'{key}[{i}]'].upper() for i in range(int(rec.get(f'{key}Count', 0) or 0))]


def _results(rec: dict) -> list:
    """FNV line `rec`'s fields its converted fragments come from."""
    return [key for key in rec if key.startswith(RESULTS)]


def _parts(rec: dict) -> int:
    """How many FO4 lines FNV line `rec` splits into (part)."""
    return part(rec, 1).get(PARTS, 1)


def _way(rec: dict) -> tuple:
    """What FNV line `rec` authors of where the talk goes after it."""
    count = {'ResponseCount': str(_parts(rec))}
    return int(rec.get('DATA.Flags', 0) or 0) & GOODBYE, *(_listed(rec, k) if k not in count else count[k] for k in FOLLOWS)


def _tests(conditions: bytes) -> list:
    """Packed `conditions` as subrecords."""
    return subrecords(conditions)


def _block(subs: list, tags: frozenset, new: list) -> list:
    """`subs` with its run of `tags` as `new`."""
    at = next((i for i, (tag, _) in enumerate(subs) if tag in tags), len(subs))
    return [s for s in subs[:at] if s[0] not in tags] + new + [s for s in subs[at:] if s[0] not in tags]


def _spliced(subs: list, old: list, new: list, empty_at: 'int | None') -> 'list | None':
    """`subs` with the run `old` of its conditions as `new`; an empty `old` puts `new` at `empty_at` (None: last);
    None when it has no such run."""
    held = [s for s in subs if s[0] in CONDITIONS]
    if old == new:
        return subs
    at = next((i for i in range(len(held) - len(old) + 1) if held[i:i + len(old)] == old), None) if old else (
        len(held) if empty_at is None else empty_at)
    if at is None:
        return None
    out = held[:at] + new + held[at + len(old):]
    if held:
        return _block(subs, CONDITIONS, out)
    after = 1 + max(i for i, (tag, _) in enumerate(subs) if tag in RESPONSES or tag in (b'ENAM', b'VMAD'))
    return subs[:after] + out + subs[after:]


def _flagged(subs: list, old: int, new: int) -> list:
    """`subs` with INFO flags `old` cleared and `new` set."""
    return [(tag, struct.pack('<H', struct.unpack_from('<H', data)[0] & ~old | new) + data[2:]) if tag == b'ENAM'
            else (tag, data) for tag, data in subs]


def _reworded(subs: list, prompts: dict) -> list:
    """Option `subs` with its text as `prompts` ({old: new}) reword it, its tag kept."""
    for old, new in prompts.items():
        changed = _suffixed(subs, old, new, (b'RNAM', b'NAM1'))
        if changed != subs:
            return changed
    return subs


def _suffixed(subs: list, old: str, new: str, tags: tuple = (b'RNAM',)) -> list:
    """`subs` with prompt `old` of its `tags` texts, behind a `[tag] ` or alone, as `new`."""
    was, now = (utf8(text.encode('cp1252', errors='replace')) + b'\0' for text in (old, new))
    if not old or not new or old == new:
        return subs
    return [(tag, data[:-len(was)] + now) if tag in tags and (data == was or data.endswith(b'] ' + was)) else (tag, data)
            for tag, data in subs]
