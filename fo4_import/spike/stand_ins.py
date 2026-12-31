"""The vanilla creatures that play as FNV's in our build and take FNV's clips on their own skeletons: which FNV bone
turns which of theirs, the behavior graph and events their dynamic idles use, and how their size compares.

A creature on a rig of our own (creatures.Routes.rig) is not here: its clips play as they are. One whose body FNV's
bones don't fit (Fallout 4's four-legged mirelurk under FNV's two-legged one) is left out.

See: docs/fork/fo4_idles.md#creatures
"""

from dataclasses import dataclass

#: FNV legs, solved so each foot stays where FNV's is.
LEGS = tuple(tuple(f'Bip01 {side} {bone}' for bone in ('Thigh', 'Calf', 'Foot')) for side in 'LR')
#: FNV's toes, on the floor when it stands.
TOES = ('Bip01 L Toe0', 'Bip01 R Toe0')
#: FNV's arms and hands, each with the bone showing which way the part is rolled: the elbow's bend, the thumb.
ARM_SIDES = {f'Bip01 {side} {part}': f'Bip01 {side} {shown}' for side in 'LR'
             for part, shown in (('UpperArm', 'Hand'), ('Forearm', 'UpperArm'), ('Hand', 'Finger0'))}
#: FNV's head, which looks as far from its rest as FNV's does whatever its neck's build.
HEAD = 'Bip01 Head'
#: The parts turned as far from rest as FNV's: the head, and the feet, whose soles lie flat at rest.
LEVEL = (HEAD, *(leg[-1] for leg in LEGS))
#: The side's letter in an FO4 bone name of a chain (both).
SIDE = '#'
#: FNV loop counts (min, max) meaning "forever", FO4's looping seconds meaning the same.
FOREVER = (255, 255)


# ---------------------------------------------------------------------------
# Tables
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Joints:
    """{FNV bone: the stand-in's bone}, {FNV bone: the FNV bone its part runs to}, {FNV bone: the one whose turn from
    rest it takes}, {FNV bone: the one showing its roll}, {stand-in's bone: the mapped one whose turn it takes} and the
    stand-in's rods [(bone, the bone it points at)], both ways."""
    bones: dict
    ends: dict
    follow: dict
    sides: dict
    twins: dict
    rods: tuple = ()


@dataclass(frozen=True)
class StandIn:
    """A vanilla creature FNV's plays as: its race, animation folder and skeleton (under Meshes), its joints, its
    behavior graph and (once, looped) idle events, the bone that carries the body, whether its idles' root motion moves
    it, its legs' length over FNV's (0: FNV's own distances are kept), how much higher its body hangs than FNV's and
    how much farther ahead it stands, the FNV legs solved and [(FNV ANIO model, its own ANIO)]."""
    race: int
    folder: str
    skeleton: str
    joints: Joints
    graph: str
    events: tuple
    com: str = 'COM'
    driven: bool = True
    size: float = 1.0
    lift: float = 0.0
    ahead: float = 0.0
    legs: tuple = LEGS
    props: tuple = ()

    @property
    def scale(self) -> float:
        """How many times as far as FNV's its bones move."""
        return self.size or 1.0


def both(fnv: str, fo4: str) -> list:
    """Both sides' chains (joints) of FNV bones `fnv` and `fo4`."""
    return [('/'.join(f'Bip01 {side} {bone}' for bone in fnv.split('/')), fo4.replace(SIDE, side)) for side in 'LR']


def joints(chains: list, sides: dict, alone: tuple = ()) -> Joints:
    """The Joints of `chains` [(FNV bones, the stand-in's), `/` between]: each part runs to its chain's next bone, a
    chain's last takes the turn of the one before it unless another chain goes on from it or it is one of `alone`."""
    bones, ends, last = {}, {}, {}
    for fnv, fo4 in chains:
        names = fnv.split('/')
        bones.update(zip(names, fo4.split('/'), strict=True))
        ends.update(zip(names, names[1:]))
        last.update(zip(names[-1:], names[-2:-1]))
    follow = {bone: leader for bone, leader in last.items() if bone not in ends and bone not in alone}
    return Joints(bones, ends, follow, sides, {})


def fingers(*fo4: str) -> list:
    """Chains of FNV's Finger0 (the thumb) and on onto `fo4`'s."""
    return [chain for n, names in enumerate(fo4) for chain in
            both('/'.join(f'Finger{n}{joint}' for joint in ('', '1', '2')[:names.count('/') + 1]), names)]


# ---------------------------------------------------------------------------
# Creatures with legs
# ---------------------------------------------------------------------------

def _super_mutant() -> StandIn:
    """Fallout 4's super mutant (SuperMutantRace)."""
    chains = [('Bip01 Pelvis', 'COM'), ('Bip01 Spine/Bip01 Spine1/Bip01 Neck/Bip01 Head', 'Spine1/Chest/Neck/Head'),
              *both('Thigh/Calf/Foot', '#Leg_Thigh/#Leg_Calf/#Leg_Foot'), *both('Toe0', '#Leg_Toe1'),
              *both('Clavicle/UpperArm/Forearm/Hand/Finger2',
                    '#Arm_Collarbone/#Arm_UpperArm/#Arm_ForeArm1/#Arm_Hand/#Arm_Finger31'),
              *fingers(*('/'.join(f'#Arm_Finger{n}{joint}' for joint in (1, 2, 3)) for n in range(1, 6)))]
    return StandIn(0x01A009, 'Actors\\Supermutant\\Animations', 'meshes\\actors\\supermutant\\characterassets\\skeleton.hkx',
                   joints(chains, ARM_SIDES, LEVEL), 'Actors\\Supermutant\\Behaviors\\SuperMutantBehavior.hkx',
                   ('dyn_Activation', 'dyn_ActivationLoop'), size=0.967)


def _ghoul() -> StandIn:
    """Fallout 4's feral ghoul (FeralGhoulRace)."""
    chains = [('Bip01 Pelvis', 'COM'),
              ('Bip01 Spine/Bip01 Spine1/Bip01 Spine2/Bip01 Neck/Bip01 Head', 'SpineRoot/Spine1/Spine2/Neck/Head'),
              *both('Thigh/Calf/Foot', '#Thigh/#Calf/#Foot'), *both('Toe0', '#Toe1'),
              *both('Clavicle/UpperArm/Forearm/Hand/Finger2', '#Collarbone/#UpperArm/#ForeArm1/#Hand/#Middle'),
              *fingers(*(f'#{name}/#{name}1/#{name}2' for name in ('Thumb', 'Index', 'Middle', 'Ring', 'Pinky')))]
    return StandIn(0x06B4EC, 'Actors\\FeralGhoul\\Animations', 'meshes\\actors\\feralghoul\\characterassets\\skeleton.hkx',
                   joints(chains, ARM_SIDES, LEVEL), 'Actors\\FeralGhoul\\Behaviors\\RootBehavior.hkx',
                   ('DynamicAnim', 'dynamicAnimLooping'), size=1.03)


def _deathclaw() -> StandIn:
    """Fallout 4's deathclaw (DeathclawRace); its graph loops an idle in combat only."""
    chains = [('Bip01 Pelvis', 'COM'),
              ('Bip01 Spine/Bip01 Spine1/Bip01 Spine2/Bip01 Neck/Bip01 Neck1/Bip01 Head',
               'SpineRoot/Spine01/Spine02/NeckRoot/Neck01/Head'),
              ('Bip01 Tail/Bip01 Tail1/Bip01 Tail2/Bip01 Tail3/Bip01 Tail4/Bip01 Tail5', 'Tail1/Tail2/Tail3/Tail4/Tail5/Tail6'),
              *both('Thigh/Calf/Foot', '#Thigh/#Calf/#Foot'), *both('Toe1', '#Toe1'), *both('Toe11', '#Toe3'),
              *both('Clavicle/UpperArm/Forearm/Hand/Finger2', '#ArmClavicle/#ArmUpperArm/#ArmForeArm/#ArmHand/#ArmMiddle2'),
              *fingers('#ArmThumb1/#ArmThumb2', *(f'#Arm{name}2/#Arm{name}3' for name in ('Index', 'Middle', 'Ring', 'Pinky')))]
    return StandIn(0x01DB4A, 'Actors\\Deathclaw\\Animations', 'meshes\\actors\\deathclaw\\characterassets\\skeleton.hkx',
                   joints(chains, ARM_SIDES, LEVEL), 'Actors\\Deathclaw\\Behaviors\\DeathclawRootBehavior.hkx',
                   ('dyn_Activation',) * 2, size=1.083)


def _behemoth() -> StandIn:
    """Fallout 4's super mutant behemoth (SupermutantBehemothRace), with three fingers for FNV's four."""
    chains = [('Bip01 Pelvis', 'COM'),
              ('Bip01 Spine/Bip01 Spine1/Bip01 Neck/Bip01 Neck1/Bip01 Head', 'Spine1/Chest/Neck1/Neck2/Head'),
              *both('Thigh/Calf/Foot', '#Leg_Thigh/#Leg_Knee/#Leg_Ankle'), *both('Toe0', '#Leg_Toe1'),
              *both('Clavicle/UpperArm/Forearm/Hand/Finger2', '#Arm_Collarbone/#Arm_Shoulder/#Arm_Elbow/#Arm_Wrist/#Arm_Mid1'),
              *fingers(*('/'.join(f'#Arm_{name}{joint}' for joint in (1, 2, 3)) for name in ('Thumb', 'Index', 'Mid', 'Pinky')))]
    return StandIn(0x0BB7D9, 'Actors\\SuperMutantBehemoth\\Animations',
                   'meshes\\actors\\supermutantbehemoth\\characterassets\\skeleton.hkx',
                   joints(chains, ARM_SIDES, LEVEL), 'Actors\\SuperMutantBehemoth\\Behaviors\\BehemothRootBehavior.hkx',
                   ('DynamicAnim', 'dynamicAnimLooping'), size=1.212)


def _dog() -> StandIn:
    """Dogmeat (DogmeatRace), whose feet stand 17.5 units behind where FNV's dog has them."""
    chains = [('Bip01 Pelvis', 'Dogmeat_COM'),
              ('Bip01 Spine/Bip01 Spine1/Bip01 Spine3/Bip01 Neck/Bip01 Neck2/Bip01 Head',
               '/'.join(f'Dogmeat_{bone}' for bone in ('Spine1', 'Spine2', 'Spine3', 'Neck1', 'Neck2', 'Head'))),
              ('/'.join(f'Bip01 Spine0 Tail{n}' for n in ('', '1', '2', '3', '4')),
               '/'.join(f'Dogmeat_Tail{n}' for n in range(1, 6))),
              (' Bip01 Ponytail3 tunge/Bip01 Ponytail31/Bip01 Ponytail32', 'Dogmeat_Tongue1/Dogmeat_Tongue3/Dogmeat_Tongue4'),
              ('Bip01 Head1 Jaw', 'Dogmeat_Jaw'),
              *((f'Bip01 Ponytail{n}/Bip01 Ponytail{n}1', f'Dogmeat_Ear_{side}1/Dogmeat_Ear_{side}2') for n, side in ((1, 'L'), (2, 'R'))),
              *both('Thigh/Calf/Foot', '/'.join(f'Dogmeat_Rear_#Leg{part}' for part in ('1', '2', 'Ankle'))),
              *both('Clavicle/UpperArm/Forearm/Hand',
                    '/'.join(f'Dogmeat_Front_#Leg{part}' for part in ('Collarbone', '1', '2', 'Ankle'))),
              *both('Toe0', 'Dogmeat_Rear_#LegToe1'), *both('Finger0', 'Dogmeat_Front_#LegToe1')]
    front = tuple(tuple(f'Bip01 {side} {bone}' for bone in ('UpperArm', 'Forearm', 'Hand')) for side in 'LR')
    return StandIn(0x01D698, 'Actors\\Dogmeat\\Animations', 'meshes\\actors\\dogmeat\\characterassets\\skeleton.hkx',
                   joints(chains, {}, (*LEVEL, *(leg[-1] for leg in front))), 'Actors\\Dogmeat\\Behaviors\\DogmeatRoot.hkx',
                   ('dynamicIdle', 'dynamicIdleLoop'), 'Dogmeat_COM', ahead=-17.5, legs=LEGS + front)


# ---------------------------------------------------------------------------
# Robots
# ---------------------------------------------------------------------------

def _protectron() -> StandIn:
    """Fallout 4's protectron (ProtectronRace); its idles play on the spot."""
    chains = [('Bip01 Pelvis', 'COM'), ('Bip01 Spine/Bip01 Neck', 'Spine1/Chest'), (HEAD, 'HeadNod'),
              *both('Thigh/Calf/Foot', '#UpperLegBiped/#LowerLegBiped/#FootBiped'), *both('Toe0', '#ToeBiped'),
              *both('Clavicle/UpperArm/Forearm/Hand/Finger0', '#Clavicle/#UpperArm/#Forearm1/#HandTurn/#Finger1_1'),
              *fingers(*(f'#Finger{n}_1/#Finger{n}_2' for n in (1, 3, 2)))]
    return StandIn(0x0DFB33, 'Actors\\CreateABot\\Animations\\Protectron',
                   'meshes\\actors\\createabot\\characterassets\\skeleton.hkx', joints(chains, {}, ('Bip01 Neck', *LEVEL)),
                   'Actors\\CreateABot\\Behaviors\\CreateABotBehavior.hkx', ('dyn_Flavor', 'dyn_FlavorLooping'),
                   driven=False, size=1.226)


def _gutsy() -> StandIn:
    """Fallout 4's Mister Handy and Gutsy (HandyRace), whose three arms and three eyes turn as FNV's do."""
    arms = (('R Thigh Front', 'R Thigh Front01', 'R Calf front', 'R Calf front01', 'R FootFront', 'R FootFront 01',
             'R Toe 1 Front'),
            ('R Thigh', 'R Thigh01', 'R Calf', 'R Calf 01', 'R Foot', 'R Foot 01', 'R Toe'),
            ('L Thigh', 'L Thigh 01', 'L Calf', 'L Calf 01', 'L Foot', 'L Foot 01', 'L Toe 1'))
    eyes = (('Neck 02', 'Neck 04', 'Head'), ('R UpperArm', 'R Forearm', 'R Hand'), ('L UpperArm', 'L Forearm', 'L Hand'))
    chains = [('Bip01 NonAccum', 'COM'), ('Bip01 Spine', 'Spine1'), ('Bip01 Spine 01', 'Ring')]
    chains += [('/'.join(f'Bip01 {bone}' for bone in limb), '/'.join(f'{part}{i}|{n}' for i in range(1, len(limb) + 1)))
               for part, limbs in (('Arm', arms), ('EyeArm', eyes)) for n, limb in enumerate(limbs)]
    return StandIn(0x0359F4, 'Actors\\Robot\\Animations', 'meshes\\actors\\robot\\characterassets\\skeleton.hkx',
                   joints(chains, {}, tuple(f'Bip01 {limb[-1]}' for limb in arms + eyes)),
                   'Actors\\Robot\\Behaviors\\RobotBehavior.hkx', ('dynamicIdle_AnimDriven', 'dynamicIdle_Looping_MidArm'),
                   lift=14.0, legs=())


# ---------------------------------------------------------------------------
# Liberty Prime
# ---------------------------------------------------------------------------

def _prime_side(side: str) -> tuple:
    """(bones, part ends, twins) of one side of Liberty Prime."""
    fnv, arm, leg = f'Bip01 {side} ', f'{side}Arm_', f'{side}Leg_'
    bones = {fnv + 'Thigh': leg + 'Thigh', fnv + 'Calf': leg + 'Knee', fnv + 'Foot': leg + 'Ankle',
             fnv + 'UpperArm': arm + ('Shoulder' if side == 'R' else 'ShoulderTwist'), fnv + 'Forearm': arm + 'Elbow',
             fnv + 'Hand': arm + 'Wrist', fnv + 'Finger0': arm + 'Thumb1', fnv + 'Finger01': arm + 'Thumb2'}
    for n, finger in ((1, 'Index'), (2, 'Mid'), (3, 'Pinky')):
        bones |= {f'{fnv}Finger{n}{joint or ""}': f'{arm}{finger}{joint + 1}' for joint in range(3)}
    ends = {fnv + a: fnv + b for a, b in (('Thigh', 'Calf'), ('Calf', 'Foot'), ('UpperArm', 'Forearm'), ('Forearm', 'Hand'))}
    twins = {leg + 'ShinComp': leg + 'Knee', leg + 'HipPlate': leg + 'Thigh'}
    return bones, ends, twins | ({arm + 'Shoulder': arm + 'ShoulderTwist'} if side == 'L' else {})


def _prime_rods() -> tuple:
    """Liberty Prime's pistons, each with its other half."""
    out = [(f'{s}{limb}_{{}}_Piston', 'Up', 'Low') for s in 'RL' for limb in ('Thigh_R', 'Thigh_F', 'Tricep', 'Bicep')]
    out += [(f'{s}Chest_{side}_{{}}_Pivot', 'Up', 'Low') for s in 'RL' for side in ('F_Out', 'F_In', 'R_Out', 'R_In')]
    out += [(f'{s}{{}}_{side}_Piston', 'Shin', 'Ankle') for s in 'RL' for side in ('In', 'Out')]
    return tuple((name.format(a), name.format(b)) for name, a, b in out)


def _prime() -> StandIn:
    """Fallout 4's Liberty Prime (LibertyPrimeRace), who keeps FNV's distances: he climbs down a real cliff."""
    (lb, le, lt), (rb, re, rt) = _prime_side('L'), _prime_side('R')
    trunk = {'Bip01 Pelvis': 'COM', 'Bip01 Spine': 'Spine1', 'Bip01 Spine3': 'Chest', 'Bip01 Neck': 'Neck', HEAD: 'Head'}
    up = {'Bip01 Spine': 'Bip01 Spine3', 'Bip01 Spine3': 'Bip01 Neck', 'Bip01 Neck': HEAD}
    return StandIn(0x108019, 'Actors\\LibertyPrime\\Animations',
                   'meshes\\actors\\libertyprime\\characterassets\\skeleton.hkx',
                   Joints({**trunk, **lb, **rb}, {**up, **le, **re}, {}, {}, {**lt, **rt}, _prime_rods()),
                   'Actors\\LibertyPrime\\Behaviors\\LibertyPrimeRootBehavior.hkx', ('dyn_Activation',) * 2, size=0.0,
                   props=(('dlc03\\animobjects\\dlc03primescaneffectsanimobject.nif', 'LibertyPrimeAnimObject'),))


# ---------------------------------------------------------------------------
# Which plays a clip
# ---------------------------------------------------------------------------

#: FNV skeleton folder (lower case, under meshes) -> the vanilla creature that plays its furniture and idles.
CREATURES = {'creatures\\libertyprime': _prime(), 'creatures\\smspinebreaker': _super_mutant(),
             'creatures\\ghoul': _ghoul(), 'creatures\\deathclaw': _deathclaw(), 'creatures\\smbehemoth': _behemoth(),
             'creatures\\protectron': _protectron(), 'creatures\\mistergutsy': _gutsy(), 'creatures\\dog': _dog()}


def folder_of(rec: dict) -> str:
    """The FNV skeleton folder of IDLE `rec`'s clip (lower case, under meshes)."""
    return '\\'.join(rec.get('Model.MODL', '').lower().replace('/', '\\').split('\\')[:2])


def stand_in(rec: dict) -> 'StandIn | None':
    """The CREATURES stand-in playing IDLE `rec`'s clip; None for no clip of one."""
    return CREATURES.get(folder_of(rec)) if rec.get('Model.MODL', '').lower().endswith('.kf') else None


def loops_of(rec: dict) -> tuple:
    """FNV idle `rec`'s (min, max) loop counts."""
    return int(rec.get('DATA.LoopMin', 0) or 0), int(rec.get('DATA.LoopMax', 0) or 0)


def loops_on(rec: dict, events: tuple) -> bool:
    """Whether FNV idle `rec` loops until stopped, `events` (once, looped) two."""
    return loops_of(rec) == FOREVER and events[0] != events[1]
