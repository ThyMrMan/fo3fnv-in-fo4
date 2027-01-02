"""A plugin's edits of its masters' lines, put on the masters' own INFOs.

A mod that rewords a master's line overrides one record in FO3/FNV, and the last plugin loaded wins. Our build makes
that line into one INFO per place it is said (an answer, a scene's step, a bark topic, a radio program), all keyed in
the master's ledger by the line and the place. So each edited line changes each of those INFOs: the master's record
is taken as built, and only what the edit changes is replaced (the texts, the conditions, the result script, the
flags, the prompt, where the talk goes on). Everything the master's build put there for its own scenes stays.
A line the mod deletes stays as the master's with a condition that never passes (NEVER), as Fallout4.esm's own DLC
delete no INFO; a mod restoring it takes that off. A line it moves to another topic is said there by the mod's own
INFO, and no more where the master says it. A quest's dialogue conditions close each of its lines, so a mod changing
them changes the masters' lines of that quest it does not hold too.

What changed is judged by converting the line twice, as its masters hold it and as the plugin does. A part that
converts the same is left alone, so an edit FO4 has no place for writes nothing. The plugin ships its own copy of the
script of each line it holds, so a line whose copy has properties the master's lacks gets them, its source changed or not.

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
from fo4_import.spike.script import FRAGMENT, record_name
from fo4_import.spike.say_topics import MANAGED, PARTS, masters_own, raws, with_conditions, with_quest
from fo4_import.spike.skill_tags import tagged
from fo4_import.spike.speech_checks import CHECK_SCRIPT, check_rows, helpers
from record_convert.base.plugin_reader import subrecords
from record_convert.base.writer import pack_subrecord

#: A line's ledger key: the line, its part, the topic or challenge line it is copied for, its place.
LINE_KEY = re.compile(r'INFO ([0-9A-F]{8}) (\d+)(?: via ([0-9A-F]{8}))?(?: at (.*))?$')
#: A menu option's ledger key, ending in the FNV topic it offers.
OPTION_KEY = re.compile(r'INFO option .* ([0-9A-F]{8})$')
#: The places whose line leads the player's talk on: an answer, a scene's step, a greeting, a talk.
LEADS = re.compile(r"answer|\('(?:line|part)'|\S+ (?:greeting$|talk )")
#: An INFO's subrecords by part: an option's texts, the responses, the conditions, the scene it starts.
OPTION_TEXTS = (b'RNAM', b'NAM1')
RESPONSES = frozenset({b'TRDA', b'NAM1', b'NAM2', b'NAM3', b'NAM4', b'SNAM', b'LNAM'})
CONDITIONS, SCENE = frozenset({b'CTDA', b'CIS1', b'CIS2'}), frozenset({b'TSCE', b'INTV', b'ALFA'})
#: The FNV fields that decide what follows a line, its Goodbye flag aside, and those of its result scripts.
FOLLOWS, RESULTS = ('FollowUp', 'Choice', 'ResponseCount'), ('ResultScript', 'AddTopic[')
#: How the place of an answer line is keyed (conversation._answers): the one that carries speech_checks.helpers.
ANSWER = 'answer'
#: The keys of an FNV line its conditions need, by their start.
TESTED = ('FormID', 'ParentDIAL', 'QSTI.Quest', 'Condition')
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
        self.edits = {**self._retested(theirs), **{fid: (theirs[fid], rec) for fid, rec in say.lines.items() if fid in theirs}}
        self.moved, self.said = frozenset(), frozenset()

    def _retested(self, theirs: dict) -> dict:
        """`edits` of the lines the plugin leaves its masters (`theirs`: living) in quests whose dialogue conditions it
        changes, each cut to its conditions."""
        out, quests = {}, self.say.quest_conditions
        for rec in self.say.outside:
            fid = rec['FormID'].upper()
            new = with_quest(rec, quests.get(rec.get('QSTI.Quest', '').upper(), []))
            if fid in theirs and raws(new) != raws(theirs[fid]):
                out[fid] = tuple({k: v for k, v in line.items() if k.startswith(TESTED)} for line in (theirs[fid], new))
        return out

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
        self._moves()
        held = master_records(self.builder.built, {fid: b'INFO' for fid in found}, self.builder.masters)
        counts = self.builder.counts
        self.homes = homes(self.builder, frozenset(held)) if held else {}
        for fid in sorted(held):
            subs = subrecords(held[fid][1])
            line, place, option = found[fid]
            self.say.checks += self._checks(fid, line, place, form_map) if line else []
            merged = _reworded(subs, prompts.get(option, ()), OPTION_TEXTS) if option else Merge(
                self, talks, form_map, self.homes[fid][1]).of(subs, line, place, self._silenced(fid, line))
            if merged != subs:
                body = b''.join(pack_subrecord(tag.decode('latin-1'), data) for tag, data in merged)
                self.records[fid] = pack_fo4_record('INFO', fid, held[fid][0], body)
            counts['master options reworded' if option and merged != subs else 'master lines edited' if merged != subs
                   else 'master lines whose edit changes nothing here'] += 1

    def _checks(self, fid: int, line, place: str, form_map: dict) -> list:
        """The links rows (check_rows) of master's INFO `fid` of key `line` at `place`: an answer the plugin gives
        another number, whose master's own row the menu DLL would show."""
        if line[1] not in self.edits or line[2] != '1' or not place.startswith(ANSWER):
            return []
        old, new = (check_rows(fid, rec, self.say.tags.of(rec), form_map, self.builder.scripts)
                    for rec in self.edits[line[1]])
        return [row for row in new if row not in old + self.say.checks]

    def _moves(self) -> None:
        """`said`: the INFOs this build says lines with; `moved`: the lines the plugin puts in another topic that an
        INFO of its own says."""
        own = self.builder.writer.own_index
        self.said = frozenset(fid for fid, _ in self.say.voiced)
        anew = {rec['FormID'].upper() for fid, rec in self.say.voiced if fid >> 24 == own}
        self.moved = frozenset(fid for fid in anew & self.edits.keys()
                               if len({rec['ParentDIAL'].upper() for rec in self.edits[fid]}) > 1)

    def _silenced(self, fid: int, line) -> bool:
        """Whether the master's INFO `fid` of key `line` (LINE_KEY) is said no more."""
        if not self.gone.isdisjoint((line[1], line[3])):
            return True
        return line[1] in self.moved and fid not in self.said

    def _places(self, topics: dict) -> dict:
        """{INFO: (its line key's match, its place, None)} of the masters' INFOs saying an edited line, as the last to
        load numbers them; {INFO: (None, '', topic)} of their options on one of `topics` (_prompts)."""
        out, edited = {}, self.edits.keys() | self.gone
        for fid, key in master_infos(self.builder):
            line, option = LINE_KEY.match(key), OPTION_KEY.match(key)
            if line and not edited.isdisjoint((line[1], line[3])):
                out[fid] = line, line[4] or '', None
            elif option and option[1] in topics:
                out[fid] = None, '', option[1]
        return out

    def _prompts(self) -> dict:
        """{FNV topic: [(prompt a master shows, the plugin's, whether that is all it shows)]} of the prompts, tags
        and topic names the plugin changes (labels)."""
        out, dials = collections.defaultdict(list), masters_own(self.builder.export_dir, 'DIAL') if self.edits else {}
        for fid, rec in self.say.dials.items():
            old = dials.get(fid.upper(), {}).get('FULL')
            if old and rec.get('FULL') and rec['FULL'] != old:
                out[fid.upper()].append((R.shown(old), R.shown(rec['FULL']), False))
        for old, new in self.edits.values():
            if changed := self.labels(old, new, dials):
                out[old['ParentDIAL'].upper()][:0] = changed
        return out

    def labels(self, old: dict, new: dict, dials: 'dict | None' = None) -> list:
        """[(shown for a line `old`, for it as edited, `new`, whether that is the whole text)] where they differ:
        its prompt, or its topic's, led by its skill tag; then the prompt behind any other tag."""
        name = self.say.dials.get(new['ParentDIAL'], {}).get('FULL', '')
        was = (dials or {}).get(old['ParentDIAL'].upper(), {}).get('FULL', name)
        before, after = old.get('Prompt') or was, new.get('Prompt') or name
        if not before or not after:
            return []
        whole = (R.shown(tagged(text, self.say.tags.of(rec))) for text, rec in ((before, old), (after, new)))
        return [row for row in ((*whole, True), (R.shown(before), R.shown(after), False)) if row[0] != row[1]]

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

    def of(self, subs: list, line, place: str, silenced: bool) -> list:
        """INFO `subs` ([(tag, data)]) of ledger key `line` (LINE_KEY) at `place`, edited; never said when `silenced`.
        A failure copy passes on its challenge line's conditions, then its own."""
        subs = [s for s in subs if s != NEVER[0]]
        if silenced:
            return _spliced(subs, [], NEVER, 0)
        pair, challenge, number = self.edits.edits.get(line[1]), self.edits.edits.get(line[3]), int(line[2])
        subs = self._conditions(subs, *challenge) if challenge and number == 1 else subs
        if pair is None:
            return subs
        old, new = (part(rec, number) if number <= parts(rec) else None for rec in pair)
        if old is None or new is None:
            return subs
        subs = self._conditions(subs, old, new) if number == 1 else subs
        subs = self._said(subs, old, new)
        subs = _reworded(subs, self.edits.labels(old, new))
        subs = self._counted(subs, old, new) if number == 1 and place.startswith(ANSWER) else subs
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
        texts = [[s for s in subrecords(R.pack_info(0, 0, said.lines, notes=notes, idles=said.idles,
                                                     faces=said.faces, sounds=said.sounds)[24:])
                  if s[0] in RESPONSES] for said in (before, after)]
        if texts[0] != texts[1]:
            subs = _block(subs, RESPONSES, texts[1])
        if before.flags != after.flags:
            subs = _flagged(subs, before.flags, after.flags)
        ran = self._relinked(new) or any(old.get(k) != new.get(k) for k in _results(old) + _results(new))
        if ran or before.scripts != after.scripts:
            subs = self._scripted(subs, new, after, ran)
        return subs

    def _relinked(self, new: dict) -> bool:
        """Whether the plugin's copy of `new`'s script has more properties (line_adds)."""
        scripts = self.edits.builder.scripts
        return bool(scripts and scripts.links.line_adds(record_name(FRAGMENT, new['FormID'])))

    def _scripted(self, subs: list, new: dict, said, ran: bool) -> list:
        """`subs` with `new`'s helper scripts (`said`), and its fragments when `ran`."""
        runs = ran and (any(new.get(k) for k in _results(new)) or self._relinked(new))
        ours = self.say.vmad(new, list(said.scripts)) if runs else object_scripts(list(said.scripts))
        return self._with_scripts(subs, ours, MANAGED, ran)

    def _counted(self, subs: list, old: dict, new: dict) -> list:
        """Answer `subs` with the check script of `new` where `old`'s differs."""
        was, now = (helpers(self.edits.builder, rec, self.say.tags.of(rec), self.form_map)
                    for rec in (old, new))
        return subs if was == now else self._with_scripts(subs, object_scripts(now), frozenset({CHECK_SCRIPT}), False)

    def _with_scripts(self, subs: list, ours: bytes, managed: frozenset, ran: bool) -> list:
        """`subs` with VMAD `ours` in place of its `managed` scripts, and of its fragments when `ran` (info_with)."""
        kept = next((data for tag, data in subs if tag == b'VMAD'), b'')
        try:
            vmad = info_with(kept, ours, managed, ran)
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


def master_infos(builder):
    """(INFO, its ledger key as the build numbers FormIDs) of each INFO the built masters hold."""
    masters = builder.writer.master_ledgers
    for index, ledger in sorted(masters.ledgers.items()):
        for text, oid in ledger.sites.get((ID, MADE_SITE), {}).items():
            if text.startswith(("'INFO ", '"INFO ')) and index << 24 | oid in builder.in_masters:
                yield index << 24 | oid, masters.given(index, text[1:-1])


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
    """{FNV line: as the last master not deleting it holds it}, with its quest's conditions as the last master holds
    them: what the masters' builds made the line of."""
    folders = export_masters(str(export_dir))
    quests = {r['FormID'].upper(): raws(r) for folder in folders for r in exported(str(export_dir), folder, 'QUST')}
    return {r['FormID'].upper(): with_quest(r, quests.get(r.get('QSTI.Quest', '').upper(), []))
            for folder in folders for r in exported(str(export_dir), folder, 'INFO') if not deleted(r)}


def _listed(rec: dict, key: str) -> list:
    """FNV line `rec`'s Key[i] FormIDs, upper case."""
    return [rec[f'{key}[{i}]'].upper() for i in range(int(rec.get(f'{key}Count', 0) or 0))]


def _results(rec: dict) -> list:
    """FNV line `rec`'s fields its converted fragments come from."""
    return [key for key in rec if key.startswith(RESULTS)]


def parts(rec: dict) -> int:
    """How many FO4 lines FNV line `rec` splits into (part)."""
    return part(rec, 1).get(PARTS, 1)


def _way(rec: dict) -> tuple:
    """What FNV line `rec` authors of where the talk goes after it."""
    count = {'ResponseCount': str(parts(rec))}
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


def _reworded(subs: list, labels: 'list | tuple', tags: tuple = (b'RNAM',)) -> list:
    """`subs` with each of its `tags` texts as the first of `labels` (LineEdits.labels) naming it rewords it: a whole
    text, or a prompt alone or behind its `[tag] `, which stays."""
    packed = [(*(utf8(text.encode('cp1252', errors='replace')) + b'\0' for text in (old, new)), whole)
              for old, new, whole in labels]

    def text(data: bytes) -> bytes:
        """Text `data` reworded."""
        return next((data[:-len(old)] + new for old, new, whole in packed
                     if data == old or not whole and data.endswith(b'] ' + old)), data)
    return [(tag, text(data) if tag in tags else data) for tag, data in subs]
