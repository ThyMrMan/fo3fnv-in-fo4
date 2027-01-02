"""FNV creatures' attack sets as per-NPC attack data on their FO4 stand-ins.

A converted creature keeps its stand-in's body and behaviour graph, so it can
only play attacks that graph knows: its race's attack data (event names).
Each creature gets its own attack list (as vanilla's DLC04 bloodworms carry
a subset of their race's): the race's attacks, each kept or disabled (chance
0) by what FNV lets that creature do (FalloutNV.exe):

- FNV melee hits only inside its hit cone (fCombatHitConeAngle 35, 0x9a6ae0),
  so an attack aimed beside or behind (|attack angle| over it) is off;
- power attacks are off when the creature's style never power attacks or it
  has no power-attack animation (0x644810, 0x97ff60);
- charge attacks are off when its style has no rushing attack (0x9cf090).

A creature's FNV damage is its own attack damage with no per-attack or power
multiplier (0x8ae98a skips the power bonus for creatures), so every kept
attack has damage mult 1. FO4 picks one attack by weight (Attack Chance,
Fallout4.exe 0xf7b5c0), power and normal alike, so the kept entries are
weighted to give power attacks FNV's share of attacks.

See: docs/fork/fo4_pipeline.md#creature-attacks
"""

import functools
import re
import struct
from pathlib import Path

from fo4_import.havok.kf_cache import decoded
from fo4_import.nif.file import sequence_names
from fo4_import.pipeline.export_index import asset_root

from record_convert.base.plugin_reader import subrecords, walk
from record_convert.base.writer import pack_subrecord

#: FNV's melee hit cone in degrees (fCombatHitConeAngle; FalloutNV.esm does not override it).
HIT_CONE = 35.0
#: FO4 ATKD (xEdit): damage, chance, spell, flags, attack/strike angle, stagger, knockdown, recovery, AP, offset.
ATKD = struct.Struct('<2f2I6fi')
#: ATKD's Recovery Time and Stagger Offset fields (docs/fork/fo4_combat_feel.md#attack-pace).
RECOVERY, STAGGER_OFFSET = 8, 10
#: A Stagger Offset no hit staggers past: weapon stagger (at most 4) + it + the race Size difference (at most 3).
NO_STAGGER = -7
#: FO4 attack flags: power, charge.
POWER, CHARGE = 0x4, 0x8
#: The tags the attack list goes before (vanilla NPC_ order after RNAM/WNAM/ANAM).
ATTACKS_BEFORE = (b'SPOR', b'OCOR', b'GWOR', b'ECOR', b'PRKZ', b'PRKR', b'PRPS', b'FTYP', b'NTRM', b'COCT', b'CNTO',
                  b'AIDT')
#: FNV .kf file name prefixes (hand type, then movement: FalloutNV.exe 0x5f38d0); the group is the sequence's name.
KF_PREFIX = re.compile(r'^(?:pa)?(?:h2h|1hm|2hm|1hp|2hr|2ha|2hh|2hl|1gt|1md|1lm)?(?:sneak|swim|fly)?')
#: The folders under a creature's skeleton FNV plays groups from (Hurt left out); IdleAnims' are only IDLE records'.
GROUP_FOLDERS = ('.', 'locomotion', 'specialanims')
#: FNV normal-attack groups (0x1A..0x44, Attack9) and power-attack groups by direction (0x5C..0x60).
NORMAL_GROUPS = frozenset({'attackleft', 'attackright', *(f'attack{n}' for n in range(3, 10))})
POWER_GROUPS = {'attackpower': 'Normal', 'attackforwardpower': 'Forward', 'attackbackpower': 'Back',
                'attackleftpower': 'Left', 'attackrightpower': 'Right'}
#: FNV CSTD flag Choose Attack using % Chance: power-attack directions by their weights.
CHOOSE_BY_CHANCE = 0x1


def group_name(sequence: str) -> str:
    """The FNV group of a .kf sequence named `sequence`.
    See: docs/fork/fo4_auto_rig_plan.md#groups
    """
    return sequence.lower().split('_', 1)[0]


def weapon_prefix(name: str) -> str:
    """.kf file name `name`'s KF_PREFIX, lower case."""
    return KF_PREFIX.match(Path(name).stem.lower()).group(0)


@functools.cache
def clip_groups(*roots: Path) -> dict:
    """{FNV animation group: [its .kf files in `roots` and their GROUP_FOLDERS, sorted]}, a file of several roots the
    first's; {} without the folders.
    See: docs/fork/fo4_auto_rig_plan.md#groups
    """
    found, out = {}, {}
    for root in reversed(roots):
        found.update({str(kf.relative_to(root)).lower(): kf for kf in root.rglob('*.kf')
                      if str(kf.parent.relative_to(root)).lower() in GROUP_FOLDERS} if root.is_dir() else {})
    for _, kf in sorted(found.items()):
        for name in _sequences(kf):
            out.setdefault(group_name(name), []).append(kf)
    return out


def folder_clips(export_dir: Path, folder: str) -> dict:
    """clip_groups() of `folder` in every export layer, as FNV merges its archives.
    See: docs/fork/fo4_pipeline.md#creature-clips
    """
    return clip_groups(*asset_root(export_dir, 'meshes', folder).paths()) if folder else {}


def _sequences(kf: Path) -> list:
    """The sequence names of .kf `kf`: read from its string table, or decoded (an older file has none)."""
    try:
        return sequence_names(kf.read_bytes())
    except ValueError:
        return [clip.name for clip in decoded(str(kf))]


def fnv_groups(export_dir: Path, folder: str) -> frozenset:
    """The animation groups of skeleton folder `folder`'s .kf files (folder_clips)."""
    return frozenset(folder_clips(export_dir, folder))


def direction_chances(groups: frozenset, style: dict) -> dict:
    """{power-attack direction FNV can play: its weight}: a group it has, by its chance (above 0) when the style
    chooses by chance, else all alike; none when the style's power-attack chance is 0."""
    if int(style.get('CSTD.PowerAttackChance', 0) or 0) <= 0:
        return {}
    by_chance = int(style.get('CSTD.FalloutFlags', 0) or 0) & CHOOSE_BY_CHANCE
    found = {d: int(style.get(f'CSTD.PowerAttack{d}', 0) or 0) if by_chance else 1
             for g, d in POWER_GROUPS.items() if g in groups}
    return {d: chance for d, chance in found.items() if chance > 0}


def power_directions(groups: frozenset, style: dict) -> frozenset:
    """The power-attack directions FNV can play (direction_chances)."""
    return frozenset(direction_chances(groups, style))


def kind_of(flags: int) -> str:
    """The kind of an FO4 attack with ATKD flags `flags`: charge, power or normal."""
    return 'charge' if flags & CHARGE else 'power' if flags & POWER else 'normal'


def kept(values: tuple, groups: frozenset, powers: frozenset, style: dict) -> bool:
    """Whether FO4 attack `values` (ATKD fields) is one FNV's creature could make."""
    flags, angle = values[3], values[4]
    if abs(angle) > HIT_CONE:
        return False
    if flags & POWER:
        return bool(powers)
    if flags & CHARGE and int(style.get('CSTD.RushingAttackChance', 0) or 0) <= 0:
        return False
    return bool(groups & NORMAL_GROUPS) or not groups


def attacks_of(body: bytes) -> list:
    """[(ATKD bytes, ATKE bytes, its other attack subrecords packed)] of record `body`, in order."""
    attacks = []
    for tag, data in subrecords(body):
        if tag == b'ATKD':
            attacks.append([data, b'', b''])
        elif attacks and tag == b'ATKE':
            attacks[-1][1] = data
        elif attacks and tag in (b'ATKW', b'ATKS', b'ATKT'):
            attacks[-1][2] += pack_subrecord(tag.decode(), data)
    return [tuple(a) for a in attacks]


def race_attacks(fo4: bytes) -> dict:
    """{RACE FormID: attacks_of its body} of Fallout4.esm's races that have attacks."""
    return {rec.form_id: found for rec, _ in walk(fo4, b'RACE') if (found := attacks_of(rec.body))}


def power_share(style: dict, groups: 'frozenset | None' = None) -> float:
    """FNV's chance an attack is a power attack, at full fatigue: rand() % 100 <= PA% + fatigue base (0x644810); 0
    for a creature with `groups` and no direction to play (direction_chances)."""
    if groups is not None and not direction_chances(groups, style):
        return 0.0
    chance = int(style.get('CSTD.PowerAttackChance', 0) or 0)
    if chance <= 0 or chance >= 100:
        return float(chance >= 100)
    return min(1.0, (int(chance + float(style.get('CSAD.PowerAttackFatigueModBase', 0) or 0)) + 1) / 100.0)


def weights(normal: int, power: int, share: float) -> tuple:
    """(normal, power) entry weights giving power attacks `share` of FO4's weighted pick over `normal` and `power`
    kept entries, the smaller at 1 so FO4's acceptance roll (rand01() > weight rejects) never fires."""
    if not normal or not power:
        return 1.0, 1.0
    if share >= 1.0 or share <= 0.0:
        return float(share < 1.0), float(share > 0.0)
    ratio = share * normal / ((1.0 - share) * power)
    return (1.0 / ratio, 1.0) if ratio < 1.0 else (1.0, ratio)


def attack_list(attacks: list, groups: frozenset, style: dict) -> tuple:
    """(subrecords of `attacks` as FNV's creature uses them, kept count). A kept attack (one FNV's creature could
    make, not disabled by vanilla) has damage mult 1 and its group's weight (weights); charge attacks keep 1;
    the rest have chance 0. None casts a spell (effect_attacks.with_effect), and none has a recovery (paced)."""
    powers, decoded = power_directions(groups, style), [list(ATKD.unpack_from(a)) for a, _, _ in attacks]
    on = [v[1] > 0 and kept(tuple(v), groups, powers, style) for v in decoded]
    kinds = [kind_of(v[3]) for v in decoded]
    count = {k: sum(o and t == k for o, t in zip(on, kinds)) for k in ('normal', 'power')}
    normal, power = weights(count['normal'], count['power'], power_share(style))
    out = b''
    for (atkd, atke, rest), values, use, kind in zip(attacks, decoded, on, kinds):
        values[0], values[1] = (1.0, {'normal': normal, 'power': power, 'charge': 1.0}[kind]) if use else (values[0], 0.0)
        values[2] = 0
        out += pack_subrecord('ATKD', paced(ATKD.pack(*values) + atkd[ATKD.size:])) + pack_subrecord('ATKE', atke)
        out += rest
    return out, sum(on)


def paced(atkd: bytes) -> bytes:
    """ATKD `atkd` as FO3/FNV attack: no Recovery Time, and a Stagger Offset (NO_STAGGER) no hit staggers past.
    See: docs/fork/fo4_combat_feel.md#attack-pace
    """
    values = list(ATKD.unpack_from(atkd))
    values[RECOVERY], values[STAGGER_OFFSET] = 0.0, NO_STAGGER
    return ATKD.pack(*values) + atkd[ATKD.size:]


def with_attacks(race: int, subs: bytes):
    """A record edit setting ATKR to `race` and the attack list to `subs` (attack_list), where vanilla puts them."""
    block = pack_subrecord('ATKR', struct.pack('<I', race)) + subs

    def edit(record: bytes) -> bytes:
        """The subrecords with the stand-in's own attack race and list replaced."""
        out, placed = b'', False
        for tag, data in subrecords(record):
            if tag in (b'ATKR', b'ATKD', b'ATKE', b'ATKW', b'ATKS', b'ATKT'):
                continue
            if tag in ATTACKS_BEFORE and not placed:
                out, placed = out + block, True
            out += pack_subrecord(tag.decode(), data)
        return out if placed else out + block
    return edit
