"""FNV's sitting idle tree asked what plays on one furniture: the clips FNV enters, sits, talks, eats and leaves with.

FNV picks a sitter's animation from the idle tree under `Sitting`: in order,
the first idle whose conditions hold. What a seat's actor does is known
(FACTS, the furniture, its marker slot); chance and everything else is not, so
an idle behind it may play, and the ones after it too.

See: docs/fork/fo4_pipeline.md#stools
"""

from fo4_import.pipeline.export_index import export_records
from fo4_import.spike import conditions as C

#: The tree's root (EditorID, lower case).
ROOT = 'sitting'
#: The condition function naming a furniture, or a form list of furniture.
FURNITURE = 'IsCurrentFurnitureObj'
#: The one naming an actor, and what it is asked of when the actor is no one in particular.
ACTOR, ANYONE = 'GetIsID', -1
#: GetSitting's states: sitting with no idle to play, entering, sitting with one, leaving.
HOLDS, ENTERS, SITS, LEAVES = 1, 2, 3, 4
#: GetCurrentAIProcedure's values in dialogue and at a meal.
DIALOGUE, EATING = 4, 10
#: What is so of an NPC that just sits: not the player, not alerted, with no item, talk or procedure.
FACTS = {name: 0 for name in ('GetSleeping', 'IsPC1stPerson', 'GetIsAlerted', 'GetAttacked', 'IsTalking',
                              'IsChild', 'IsLastIdlePlayed', 'GetIsUsedItem', 'GetIsUsedItemType', 'GetEquipped',
                              'GetCurrentAIProcedure')} | {ACTOR: ANYONE}
#: What is so of them for an idle itself: one asking for a faction is for some of a furniture's users (smokers).
FACTION = 'GetInFaction'
IDLE_FACTS = {FACTION: 0}
#: The facts key of the factions an actor asked about is in (a frozenset): GetInFaction of one of them reads 1.
MEMBER = 'member'


class SittingIdles:
    """The sitting idles of an export's IDLE records."""

    def __init__(self, idles, export_dir):
        """The tree of `idles` (spike.idles.Idles), with `export_dir`'s form lists."""
        self.idles, self.lists = idles, {}
        for rec in export_records(export_dir, 'FLST'):
            entries = {int(v, 16) for k, v in rec.items() if k.startswith('LNAM[')}
            self.lists[int(rec['FormID'], 16)] = entries

    def playing(self, slot: int, furniture: int, state: int, **facts) -> list:
        """[(the tree's branch, ..., idle)] records of what an actor in GetSitting `state` on `furniture` (FormID) at
        marker `slot` may play, in FNV's order; `facts` over FACTS."""
        root = self.idles.names.get(ROOT)
        if root is None:
            return []
        known = {**FACTS, 'GetSitting': state, 'GetFurnitureMarkerID': slot, FURNITURE: furniture, **facts}
        return self._paths(root, known)

    def actors(self) -> set:
        """The FormIDs of the actors the tree's idles name (ACTOR), the player aside."""
        return self.named(ACTOR) - C.PLAYER_FORMS

    def factions(self) -> set:
        """The FormIDs of the factions the tree's idles ask about (FACTION)."""
        return self.named(FACTION)

    def named(self, func: str) -> set:
        """The first parameters of the tree's conditions of function `func`."""
        out, open_ = set(), [self.idles.names.get(ROOT)]
        while open_:
            for fid in self.idles.kids.get(open_.pop(), ()):
                rec = self.idles.records[fid]
                conds = [C.parse(rec[f'Condition[{i}].Raw']) for i in range(int(rec.get('ConditionCount', 0) or 0))]
                out |= {c['p1'] for c in conds if c['func'] == func}
                open_.append(fid)
        return out

    def _paths(self, parent: int, known: dict) -> list:
        """The record paths below `parent` to each idle that may play, to the first that is sure to."""
        out = []
        for rec in self.ordered(parent):
            fid = int(rec['FormID'], 16)
            held = self.holds(rec, known if fid in self.idles.kids else {**known, **IDLE_FACTS})
            if held is False:
                continue
            found = [[rec, *path] for path in self._paths(fid, known)] if fid in self.idles.kids else \
                [[rec]] if rec.get('Model.MODL', '').lower().endswith('.kf') else []
            out += found
            if found and held:
                break
        return out

    def ordered(self, parent: int) -> list:
        """The idle records under `parent` (FormID) in FNV's order: each after the one its ANAM names (none: first),
        an add-on's before its master's naming the same one."""
        kids = [self.idles.records[fid] for fid in sorted(self.idles.kids.get(parent, ()), key=lambda fid: fid >> 24)]
        after, out, open_ = {}, [], [0]
        for rec in kids:
            after.setdefault(int(rec.get('ANAM.Previous', '0') or '0', 16), []).append(rec)
        while open_:
            found = after.pop(open_[-1], None)
            if found:
                after[open_[-1]] = found[:-1]
                out.append(found[-1])
                open_.append(int(found[-1]['FormID'], 16))
            else:
                open_.pop()
        return out + [r for r in kids if r not in out]

    def holds(self, rec: dict, known: dict) -> 'bool | None':
        """Whether `rec`'s conditions hold by `known` ({function: result}); None when they may."""
        sure, either, count = True, [], int(rec.get('ConditionCount', 0) or 0)
        for i in range(count):
            cond = C.parse(rec[f'Condition[{i}].Raw'])
            either.append(self._one(cond, known))
            if cond['op_flags'] & 1 and i + 1 < count:
                continue
            if True not in either:
                if None not in either:
                    return False
                sure = None
            either = []
        return sure

    def _one(self, cond: dict, known: dict) -> 'bool | None':
        """One condition's outcome by `known`; None when it is not known."""
        func = cond['func']
        if func == FACTION and cond['p1'] in known.get(MEMBER, ()):
            return C.compare(cond, 1.0)
        if func not in known:
            return None
        result = known[func]
        if func in (FURNITURE, ACTOR):
            result = float(cond['p1'] == result or result in self.lists.get(cond['p1'], ()))
        return C.compare(cond, result)
