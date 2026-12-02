"""FNV furniture as FO4 FURN records, for the cell spike.

FNV marks each way into a seat or bed in the mesh (BSFurnitureMarker: offset,
heading toward the furniture, animation slot) and activates some of them in
the record (MNAM low bits). FO4 keeps one marker per seat in the record
(SNAM: offset, heading the actor faces, entry sides) and picks animations by
keyword. FNV's markers stand outside the furniture: a seat, stool, floor or
restrained sit is where FNV's enter animation leaves the actor, a chair
entered from the sides of its active markers, the others with vanilla's
keywords for them; a sleeper lies at FNV's sleep marker
moved to the middle of its lane across the bed. Standing furniture (a wall
lean, a special idle such as tending bar) keeps FNV's markers and takes the
keywords of vanilla's equivalent, so a package can send an actor to it.

See: docs/fork/fo4_spikes.md#spike-2-furniture
"""

import math

from fo4_import.face.fnv_head import NifFormat
from fo4_import.havok.human_clip import rooted
from fo4_import.havok.kf_cache import decoded
from fo4_import.spike import conditions as C
from fo4_import.spike import records as R

#: FNV marker animation slots: sit entered from the left, right, back and front.
SIT_LEFT, SIT_RIGHT, SIT_BACK, SIT_FRONT = 11, 12, 13, 14
#: FNV sleep slots entered from the right and left (a bed's 1 and 2, a bedroll's 4 and 3, the floor's 6 and 5).
SLEEP_RIGHT, SLEEP_LEFT = (1, 4, 6), (2, 3, 5)
#: FNV sleep slots on the floor (bedrolls, mattresses, bare ground).
SLEEP_FLOOR = (3, 4, 5, 6)
#: FO4 SNAM entry sides.
FRONT, REAR, RIGHT, LEFT = 0x1, 0x2, 0x4, 0x8
#: SNAM entry byte: the unused bits vanilla sets beside the sides, and Other, which it adds to seats with Front.
UNUSED_ENTRY, OTHER = 0xE0, 0x10
#: MNAM bits: FNV's and FO4's sit and sleep furniture flags (same bits), and FO4 Must Exit to Talk on beds.
SIT, SLEEP, MUST_EXIT_TO_TALK = 0x40000000, 0x80000000, 0x08000000
#: Record flag vanilla beds carry: Must Exit To Talk.
BED_RECORD_FLAGS = 0x10000000
#: Vanilla keywords: chairs and couches (sit animations, relaxation), beds and floor beds (sleep, their animations).
SEAT_KEYWORDS = ('AnimFurnChairSitAnims', 'FurnitureClassRelaxation')
BED_KEYWORDS = ('IsSleepFurniture', 'AnimFurnBedAnims')
FLOOR_BED_KEYWORDS = ('IsSleepFurniture', 'AnimFurnFloorBedAnims')
#: A floor bed's marker turned from a bed's: vanilla floor beds face along the mattress (0), beds across it (pi/2).
FLOOR_TURN = math.pi / 2
#: Distance across its heading within which a floor bed marker is middle, entered from both sides (vanilla: 0 or 20).
FLOOR_MIDDLE = 5.0
#: The marker models vanilla beds and floor beds name.
BED_MARKER, FLOOR_BED_MARKER = 'Markers\\SleepBed.nif', 'Markers\\MarkerSleep01.nif'
#: How far behind its front edge vanilla puts a chair's seat marker (median of 129 sit markers).
SEAT_DEPTH = 18.0
#: FNV marker headings are in thousandths of a radian.
HEADING_UNIT = 0.001
#: FNV marker slots of standing furniture: wall leaning, and the special idle (an IDLE naming the furniture plays).
WALL_LEAN, SPECIAL = 19, 22
#: Standing furniture's FO4 keywords, as vanilla's NPCInvWallLean01: by FNV marker slot.
SLOT_KEYWORDS = {WALL_LEAN: ('AnimFurnWallLean', 'FurnitureClassRelaxation', 'FurnitureSpecial',
                             'FurnitureScaleActorToOne')}
#: A special idle's FO4 keywords by the FNV idle group whose IsCurrentFurnitureObj names it (NPCBartender, NPCPushUps).
IDLE_KEYWORDS = {'BarKeeping': ('FurnitureScaleActorToOne', 'AnimFurnBartender', 'FurnitureClassWork', 'FurnitureSpecial'),
                 'PushUps': ('AnimFurnPushUps',)}
#: The keywords of special idle furniture with its own pose (traded for the bare AnimFurn), as NPCMortarOperation's.
POSED_KEYWORDS = ('FurnitureScaleActorToOne', 'AnimFurn', 'FurnitureSpecial')
#: The keywords of creature furniture with its own clip, as LibertyPrimeStepUp's; its MNAM flag Enter With Weapon Drawn.
CREATURE_KEYWORDS = ('FurnitureScaleActorToOne', 'AnimFurn', 'FurnitureAllowExitThroughGeometry',
                     'FurnitureAllowEnterThroughGeometry')
ENTER_DRAWN = 0x00800000
#: The start of the keywords HumanRaceSubGraphData picks a furniture's animations by; the one that only allows eating.
ANIM_KEYWORD, EATING = 'AnimFurn', 'AnimFurnAllowEating'
#: A converted chair's keywords: a seat's, eating allowed as on vanilla's NPC chairs (fo4_pipeline.md#seat-packages).
CHAIR_KEYWORDS = (*SEAT_KEYWORDS, EATING)
#: SNAM entry byte of vanilla's standing furniture (NPCBartender, NPCPushUps): every side.
ANY_ENTRY = 0xFF
#: FNV marker slots (FNV's GetFurnitureMarkerID idles): stool sitting, floor sitting, restrained sitting.
SIT_STOOL, FLOOR_SIT, RESTRAINED_SIT = 15, 17, 18
#: FNV marker slot of the crucifix (NVCrucifixFurniture): its own pose (furniture_poses), else a restrained sit.
CRUCIFIED = 10
#: Their FO4 (keywords, marker model), as vanilla's NpcStoolDinerIntSit01, NPCInvGroundSit, NPCPrisonerFloorSit.
SLOT_SEATS = {SIT_STOOL: (('AnimFurnBarStool', 'AnimFurnAllowEating', 'FurnitureClassRelaxation',
                           'FurnitureScaleActorToOne'), 'Markers\\MarkerBarHeight.nif'),
              FLOOR_SIT: (('AnimFurnGroundSitAnims', 'FurnitureClassRelaxation'), 'Markers\\MarkerGroundSit01.nif'),
              RESTRAINED_SIT: (('AnimFurnPrisonerFloorSit',), 'Markers\\MarkerPrisonerFloorSit.nif')}
SLOT_SEATS[CRUCIFIED] = SLOT_SEATS[RESTRAINED_SIT]
#: The FNV animation (under meshes) that takes an actor from each slot's marker onto the seat.
ENTER_ANIMS = {SIT_STOOL: 'characters\\_male\\idleanims\\stoolenter.kf',
               FLOOR_SIT: 'characters\\_male\\idleanims\\sitfloorenter.kf',
               RESTRAINED_SIT: 'characters\\_male\\idleanims\\restrainedsitenter.kf',
               WALL_LEAN: 'characters\\_male\\idleanims\\wallfrontentry.kf',
               CRUCIFIED: 'characters\\_male\\idleanims\\specialidle_nvcrucifixenter.kf',
               SIT_LEFT: 'characters\\_male\\idleanims\\chair_leftenter.kf',
               SIT_RIGHT: 'characters\\_male\\idleanims\\chair_rightenter.kf',
               SIT_BACK: 'characters\\_male\\idleanims\\chair_backenter.kf',
               SIT_FRONT: 'characters\\_male\\idleanims\\chair_forwardenter.kf'}
#: FO4 entry side of each FNV chair marker slot.
SIT_SIDES = {SIT_FRONT: FRONT, SIT_BACK: REAR, SIT_LEFT: LEFT, SIT_RIGHT: RIGHT}
#: FNV furniture animations turn the actor in quarter turns; the seated pose adds a few degrees of twist.
QUARTER = math.pi / 2


def markers(path: str) -> list:
    """FNV mesh furniture markers in file order: (x, y, z, heading in radians, animation slot)."""
    data = NifFormat.Data()
    with open(path, 'rb') as f:
        data.read(f)
    return [(p.offset.x, p.offset.y, p.offset.z, p.orientation * HEADING_UNIT, p.position_ref_1)
            for b in data.blocks if isinstance(b, NifFormat.BSFurnitureMarker) for p in b.positions]


def enter_motion(path: str) -> tuple:
    """motion() of the FNV enter animation at `path`, from its marker."""
    return motion(decoded(path)[0])


def motion(clip) -> tuple:
    """(right, forward, turn) decoded `clip` moves its actor (rooted), the turn to the nearest quarter turn. A held
    pose without Bip01 (the crucifix) moves only the body: the actor stays at its marker.
    See: docs/fork/fo4_pipeline.md#crucifix
    """
    samples = rooted(clip)[1]
    if samples is None:
        return 0.0, 0.0, 0.0
    right, forward, _, yaw = samples[-1]
    return right, forward, round(-yaw / QUARTER) * QUARTER % math.tau


def enter_motions(meshes_dir) -> dict:
    """{marker slot: enter_motion()} of the ENTER_ANIMS under FNV's `meshes_dir`."""
    paths = {slot: meshes_dir / anim for slot, anim in ENTER_ANIMS.items()}
    return {slot: enter_motion(str(path)) for slot, path in paths.items() if path.is_file()}


def _right(heading: float) -> tuple:
    """The actor's right, facing `heading`."""
    return math.cos(heading), -math.sin(heading)


def seats(marks: list, active: int, motions: dict) -> list:
    """FO4 seat markers (x, y, z, heading, entry byte) where FNV's chair enter animations (`motions`,
    enter_motions()) leave the actor: one per sit-from-front marker, or per side marker in furniture without one,
    entered from the sides of the active markers landing nearest it. A lone seat entered from the front is also
    left from both sides, as most of vanilla's.
    See: docs/fork/fo4_spikes.md#seat-landing
    """
    sits = [(i, m[4], landing(m, motions[m[4]])) for i, m in enumerate(marks) if m[4] in SIT_SIDES and m[4] in motions]
    spots = [spot for _, slot, spot in sits if slot == SIT_FRONT] or [spot for *_, spot in sits]
    sides = [0] * len(spots)
    for i, slot, (x, y, _, _) in sits:
        if active >> i & 1:
            k = min(range(len(spots)), key=lambda j: (spots[j][0] - x) ** 2 + (spots[j][1] - y) ** 2)
            sides[k] |= SIT_SIDES[slot]
    if len(sides) == 1 and sides[0] & FRONT:
        sides[0] |= LEFT | RIGHT
    return [spot + (UNUSED_ENTRY | (OTHER if side & FRONT else 0) | side,) for spot, side in zip(spots, sides) if side]


def _corners(bounds: tuple, facing: float) -> list:
    """How far each corner of `bounds` lies along `facing`."""
    return [across((bx, by), facing) for bx in (bounds[0], bounds[3]) for by in (bounds[1], bounds[4])]


def moved(point: tuple, facing: float, depth: float) -> tuple:
    """`point` moved along `facing` to `across` value `depth`, sideways kept."""
    ax, ay = math.sin(facing), math.cos(facing)
    along = point[0] * ay - point[1] * ax
    return depth * ax + along * ay, depth * ay - along * ax


def sleepers(marks: list, active: int, bounds: tuple) -> list:
    """FO4 bed markers (x, y, z, heading, entry byte) of FNV's active sleep markers, one lane each across `bounds`."""
    sleep = [(m, (m[3] + math.pi if m[4] in SLEEP_RIGHT else m[3]) % math.tau, i)
             for i, m in enumerate(marks) if m[4] in SLEEP_RIGHT + SLEEP_LEFT]
    out = []
    for lane, ((x, y, z, _, slot), facing, i) in enumerate(sorted(sleep, key=lambda s: across(s[0], s[1]))):
        if not active >> i & 1:
            continue
        corners = _corners(bounds, facing)
        depth = min(corners) + (max(corners) - min(corners)) * (lane + 0.5) / len(sleep)
        out.append(moved((x, y), facing, depth) + (z, facing, UNUSED_ENTRY | (RIGHT if slot in SLEEP_RIGHT else LEFT)))
    return out


def across(point: tuple, facing: float) -> float:
    """How far `point` lies along `facing`."""
    return point[0] * math.sin(facing) + point[1] * math.cos(facing)


def slot_seats(marks: list, active: int, motions: dict, poses=None, fid: int = 0) -> 'tuple | None':
    """(seat markers, keywords, marker model) of FNV furniture `fid` whose markers are all one SLOT_SEATS slot: each
    active marker moved and turned as the slot's enter animation (`motions`, enter_motions(); its own pose's) moves
    the actor, entered from every side as vanilla's; with the slot's own pose keyword (`poses.keyword`) when it has
    one, eating only where that has meals; None for other furniture."""
    slots = {m[4] for m in marks}
    slot = slots.pop() if len(slots) == 1 else None
    if slot not in SLOT_SEATS or slot not in motions:
        return None
    own = poses.keyword(slot, fid) if poses else None
    words, marker = SLOT_SEATS[slot]
    if own and not poses.eats(own):
        words = tuple(w for w in words if w != EATING)
    motion = own and poses.motion(own) or motions[slot]
    return entered(marks, active, motion), own_words(words, own), marker


def entered(marks: list, active: int, motion: tuple) -> list:
    """Each active marker's landing() by `motion`, entered from every side.
    See: docs/fork/fo4_pipeline.md#wall-lean
    """
    return [landing(m, motion) + (ANY_ENTRY,) for i, m in enumerate(marks) if active >> i & 1]


def landing(mark: tuple, motion: tuple) -> tuple:
    """(x, y, z, heading) where an enter animation's `motion` (right, forward, turn) leaves an actor from `mark`."""
    x, y, z, heading = mark[:4]
    right, forward, turn = motion
    (rx, ry), (fx, fy) = _right(heading), (math.sin(heading), math.cos(heading))
    return x + right * rx + forward * fx, y + right * ry + forward * fy, z, (heading + turn) % math.tau


def special_idle(idles: tuple) -> 'str | None':
    """The first of FNV idle groups `idles` FO4 has furniture for (IDLE_KEYWORDS)."""
    return next((i for i in idles if i in IDLE_KEYWORDS), None)


def own_words(words: tuple, own: 'str | None') -> tuple:
    """Keywords `words`, the ANIM_KEYWORD one traded for pose keyword `own` if any."""
    return tuple(own if own and word.startswith(ANIM_KEYWORD) and word != EATING else word for word in words)


def standing(marks: list, idles: tuple, own: 'str | None' = None, posed: tuple = POSED_KEYWORDS) -> 'tuple | None':
    """The FO4 keywords of FNV standing furniture with mesh `marks`, its special idle from FNV idle groups `idles`
    (furniture_idles), with pose keyword `own` among `posed`; () for a special idle FO4 has no furniture for and no
    pose; None when it is not standing furniture."""
    slots = {m[4] for m in marks}
    if slots == {SPECIAL}:
        return own_words(IDLE_KEYWORDS.get(special_idle(idles), posed if own else ()), own)
    words = SLOT_KEYWORDS.get(slots.pop()) if len(slots) == 1 else None
    return words and own_words(words, own)


def own_pose(marks: list, idles: tuple, fid: int, poses) -> 'str | None':
    """The pose keyword `poses` gives FNV standing furniture `fid` with mesh `marks` and FNV idle groups `idles`."""
    slots = {m[4] for m in marks}
    if slots == {SPECIAL}:
        return poses.special(special_idle(idles), fid)
    return poses.keyword(WALL_LEAN, fid) if slots == {WALL_LEAN} else None


def furniture_idles(idles: list) -> dict:
    """{FNV FURN FormID (hex, upper): (idle group EditorIDs)} of FNV IDLE records whose IsCurrentFurnitureObj
    names it."""
    out = {}
    for rec in idles:
        for i in range(int(rec.get('ConditionCount', 0) or 0)):
            cond = C.parse(rec[f'Condition[{i}].Raw'])
            if cond['func'] == 'IsCurrentFurnitureObj':
                out['%08X' % cond['p1']] = out.get('%08X' % cond['p1'], ()) + (rec.get('EditorID', ''),)
    return out


def floor_beds(placed: list) -> list:
    """Bed markers `placed` as floor bed markers: turned along the mattress (FLOOR_TURN), entered as every vanilla
    floor bed is by where its marker lies across its heading: Right on the left of the middle, Left on the right,
    both within FLOOR_MIDDLE of it.
    See: docs/fork/fo4_pipeline.md#floor-bed-sides
    """
    out = []
    for x, y, z, h, e in placed:
        heading = (h - FLOOR_TURN) % math.tau
        across = x * math.cos(heading) - y * math.sin(heading)
        side = RIGHT if across < -FLOOR_MIDDLE else LEFT if across > FLOOR_MIDDLE else RIGHT | LEFT
        out.append((x, y, z, heading, e & ~(RIGHT | LEFT) | side))
    return out


def furniture(fid: int, rec: dict, model: str, bounds: tuple, marks: list, keyword_ids: dict,
              idles: tuple = (), motions: dict = None, vmad: bytes = b'', poses=None) -> bytes:
    """The FO4 FURN of FNV furniture `rec` with converted `model` and `bounds`, its mesh's `marks` and its script
    `vmad`; a stool, floor sit or restrained sit takes slot_seats() by the enter `motions` (enter_motions());
    standing furniture (standing()) keeps each active marker where FNV has it, entered from any side, or where its
    slot's enter animation takes the actor (a wall lean: entered()); `poses` gives a slot's or special idle's own pose."""
    active = int(rec.get('MNAM.Flags', 0))
    bed = sleepers(marks, active, bounds)
    slotted = None if bed else slot_seats(marks, active, motions or {}, poses, int(rec.get('FormID', '0'), 16))
    placed = bed or (slotted[0] if slotted else seats(marks, active, motions or {}))
    floor = any(m[4] in SLEEP_FLOOR for m in marks)
    placed = floor_beds(placed) if bed and floor else placed
    flags = (SLEEP | MUST_EXIT_TO_TALK) if bed else SIT
    words, marker = ((FLOOR_BED_KEYWORDS, FLOOR_BED_MARKER) if floor else (BED_KEYWORDS, BED_MARKER)) if bed \
        else slotted[1:] if slotted else (CHAIR_KEYWORDS, '')
    own = own_pose(marks, idles, int(rec['FormID'], 16), poses) if poses and not placed else None
    creature = bool(own) and poses.creature(own)
    flags |= ENTER_DRAWN if creature else 0
    stand = None if placed else standing(marks, idles, own, CREATURE_KEYWORDS if creature else POSED_KEYWORDS)
    if stand is not None:
        motion = own and poses.motion(own) or (motions or {}).get(marks[0][4], (0.0, 0.0, 0.0))
        placed, words = entered(marks, active, motion), stand
    return R.pack_furn(fid, f'FNV_{rec["EditorID"]}', rec.get('FULL', ''), model, bounds,
                       [keyword_ids[k] for k in words], BED_RECORD_FLAGS if bed else 0,
                       flags | (1 << len(placed)) - 1, marker, placed, vmad)
