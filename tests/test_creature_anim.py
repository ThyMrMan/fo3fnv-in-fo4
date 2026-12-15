"""Creature clips: .kf decoding, root motion, visibility channels and accum bind poses."""

import os
import sys

import numpy as np
import pytest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)

from asset_convert.havok.kf_decode import decode_kf, eval_bspline, split_root_motion

DOG_DIR = os.path.join(REPO, 'export', 'Oblivion.esm', 'meshes',
                       'creatures', 'dog')
DOG_SKEL = os.path.join(DOG_DIR, 'skeleton.nif')
DOG_FORWARD = os.path.join(DOG_DIR, 'forward.kf')
DOG_IDLE = os.path.join(DOG_DIR, 'idle.kf')

needs_assets = pytest.mark.skipif(
    not os.path.exists(DOG_FORWARD), reason='Oblivion export assets missing')


# ---------------------------------------------------------------------------
# B-spline evaluation math
# ---------------------------------------------------------------------------

class TestBSplineEval:
    def test_endpoints_interpolated(self):
        ctrl = np.array([[0.0, 0], [1, 5], [2, -3], [3, 1], [4, 4]])
        v = np.array([0.0, float(len(ctrl) - 3)])
        out = eval_bspline(ctrl, v)
        assert np.allclose(out[0], ctrl[0])
        assert np.allclose(out[-1], ctrl[-1])

    def test_curve_stays_in_convex_hull(self):
        ctrl = np.array([[0.0], [1], [2], [3], [4], [5]])
        out = eval_bspline(ctrl, np.linspace(0, 3, 50))
        assert out.min() >= -1e-9 and out.max() <= 5 + 1e-9

    def test_single_control_point(self):
        ctrl = np.array([[7.0, 8, 9]])
        out = eval_bspline(ctrl, np.array([0.0, 0.5]))
        assert np.allclose(out, [[7, 8, 9], [7, 8, 9]])


# ---------------------------------------------------------------------------
# KF decoding
# ---------------------------------------------------------------------------

@needs_assets
class TestDecodeKf:
    def test_forward_clip(self):
        clip = decode_kf(DOG_FORWARD)[0]
        assert clip.name == 'Forward'
        assert abs(clip.duration - 4.0 / 3.0) < 1e-3
        assert len(clip.tracks) == 45          # all transform tracks decoded
        bones = {t.bone for t in clip.tracks}
        assert 'Bip01' in bones and 'Bip01 Spine0' in bones
        # only float channels skipped
        assert all('FloatInterpolator' in why or 'rest pose' in why
                   for _, why in clip.skipped_blocks)

    def test_quaternions_unit_and_finite(self):
        clip = decode_kf(DOG_FORWARD)[0]
        for tr in clip.tracks:
            if tr.rotations is not None:
                n = np.linalg.norm(tr.rotations, axis=1)
                assert abs(n - 1).max() < 1e-5
                assert np.isfinite(tr.rotations).all()
            if tr.translations is not None:
                assert np.isfinite(tr.translations).all()

    def test_text_keys(self):
        clip = decode_kf(DOG_FORWARD)[0]
        texts = [s.strip() for _, s in clip.text_keys]
        assert texts[0] == 'start' and texts[-1] == 'end'
        assert any(s.startswith('Enum:') for s in texts)

    def test_static_rotation_fallback(self):
        # idle.kf Spine0 B-spline has no rotation channel — must fall back to
        # the interpolator's static transform, not drop the channel
        clip = decode_kf(DOG_IDLE)[0]
        sp0 = next(t for t in clip.tracks if t.bone == 'Bip01 Spine0')
        assert sp0.rotations is not None

    def test_root_motion_split_forward(self):
        clip = decode_kf(DOG_FORWARD)[0]
        motion = split_root_motion(clip)
        assert motion is not None and motion['bone'] == 'Bip01'
        assert np.linalg.norm(motion['translations'][-1]) > 70
        track = next(t for t in clip.tracks if t.bone == 'Bip01')
        assert np.allclose(track.translations, track.translations[0])

    def test_root_motion_split_idle_none(self):
        clip = decode_kf(DOG_IDLE)[0]
        assert split_root_motion(clip) is None


# ---------------------------------------------------------------------------
# Skeleton hkx generation
# ---------------------------------------------------------------------------

@needs_assets
class TestSkeletonHkx:
    def test_bone_collection(self):
        from asset_convert.havok.hkx_skeleton import load_skeleton_bones
        bones = load_skeleton_bones(DOG_SKEL)
        # engine contract: rig root renamed to the name SSE binds by
        # (all 30 vanilla creature rigs use exactly this root bone name)
        assert bones[0].name == 'NPC Root [Root]' and bones[0].parent == -1
        assert len(bones) == 45
        # parent-before-child ordering (required by Havok)
        for i, b in enumerate(bones):
            assert b.parent < i


# ---------------------------------------------------------------------------
# Ghost/wraith dissolve: NiVisController -> bone scale (docs/creature_conversion
# ---------------------------------------------------------------------------

GHOST_DIR = os.path.join(REPO, 'export', 'Oblivion.esm', 'meshes',
                         'creatures', 'ghost')
GHOST_DEATH = os.path.join(GHOST_DIR, 'death.kf')

needs_ghost = pytest.mark.skipif(
    not os.path.exists(GHOST_DEATH), reason='ghost export assets missing')


@needs_ghost
class TestVisibilityChannels:
    """The ghost's whole death is visibility, not motion.  Dropping these
    channels left the corpse hovering upright at standing height."""

    def _clip(self):
        return decode_kf(GHOST_DEATH)[0]

    def test_death_clip_never_lowers_the_body(self):
        # The premise of the bug: holding the last frame is NOT a corpse on
        # the ground for this creature.
        clip = self._clip()
        na = next(t for t in clip.tracks if t.bone == 'Bip01 NonAccum')
        z = na.translations[:, 2]
        assert z.min() > 60.0, f'expected standing height, got {z.min()}'

    def test_visibility_channels_are_captured(self):
        clip = self._clip()
        got = {b for b, _ in clip.vis_tracks}
        for bone in ('SkinAttachment', 'AttachmentsBip', 'AttachmentsShrink',
                     'AttachmentsHead', 'AttachmentsLeftHand',
                     'AttachmentsRightHand'):
            assert bone in got, f'{bone} visibility channel dropped'

    def test_body_hides_and_ectoplasm_reveals(self):
        clip = self._clip()
        vis = dict(clip.vis_tracks)
        # body: visible -> hidden
        for bone in ('SkinAttachment', 'AttachmentsHead',
                     'AttachmentsLeftHand', 'AttachmentsRightHand'):
            v = vis[bone]
            assert v[0] == 1.0 and v[-1] == 0.0, f'{bone} {v[0]}->{v[-1]}'
        # ectoplasm: hidden -> visible
        v = vis['AttachmentsBip']
        assert v[0] == 0.0 and v[-1] == 1.0
        # shrink blob: appears then goes again
        v = vis['AttachmentsShrink']
        assert v[0] == 0.0 and v[-1] == 0.0 and v.max() == 1.0

    def test_visibility_never_becomes_an_animation_track(self):
        # A Havok clip carries bone transforms only.  Converting these curves
        # to a bone-SCALE collapse was tried and REVERTED: our merged bodies
        # skin the torso to the posing Bip01 bones (Oblivion attaches the skin
        # parts into `SkinAttachment` at RUNTIME, and that node is a SIBLING of
        # the rig), so only the single-bone head/hand parts would hide -- a
        # decapitated corpse.  The dissolve is done with AttachAshPile instead.
        clip = self._clip()
        assert clip.vis_tracks, 'visibility curves should still be decoded'
        vis_bones = {b for b, _ in clip.vis_tracks}
        stray = [t.bone for t in clip.tracks
                 if t.bone in vis_bones and t.scales is not None
                 and t.translations is None and t.rotations is None]
        assert not stray, f'visibility leaked into animation tracks: {stray}'

    def test_bool_keys_are_step_not_lerped(self):
        # every sample must be exactly shown or hidden, never in between
        clip = self._clip()
        for bone, v in clip.vis_tracks:
            assert set(np.unique(v)).issubset({0.0, 1.0}), bone


# ---------------------------------------------------------------------------
# Ghost dissolve: authored detection + the two-script VMAD
# ---------------------------------------------------------------------------


class TestVmadAppend:
    """A dissolving creature that ALSO has a converted TES4 script must carry
    both -- build_vmad_object_script writes a fixed '1 attached script'."""

    def _parse(self, data):
        import struct
        _v, _f, count = struct.unpack_from('<HHH', data, 0)
        off = 6
        out = []
        for _ in range(count):
            ln = struct.unpack_from('<H', data, off)[0]
            off += 2
            name = data[off:off + ln].decode()
            off += ln + 1
            nprops = struct.unpack_from('<H', data, off)[0]
            off += 2
            props = {}
            for _p in range(nprops):
                pl = struct.unpack_from('<H', data, off)[0]
                off += 2
                pn = data[off:off + pl].decode()
                off += pl
                ptype = data[off]
                off += 2
                if ptype == 1:
                    props[pn] = struct.unpack_from('<HhI', data, off)[2]
                    off += 8
                elif ptype == 4:
                    props[pn] = struct.unpack_from('<f', data, off)[0]
                    off += 4
                elif ptype == 3:
                    props[pn] = struct.unpack_from('<i', data, off)[0]
                    off += 4
            out.append((name, props))
        return out, off

    def test_append_to_existing_keeps_both(self):
        from script_convert.pipeline import (build_vmad_object_script,
                                             append_vmad_object_script)
        first = build_vmad_object_script('TES4_Existing', {'X': 0x00012345})
        both = append_vmad_object_script(
            first, 'TES4_GhostDissolve',
            object_props={'AshPile': 0x00101048},
            value_props={'DeathAnimSeconds': ('float', 1.25)})
        scripts, consumed = self._parse(both)
        assert [n for n, _ in scripts] == ['TES4_Existing',
                                           'TES4_GhostDissolve']
        assert scripts[0][1]['X'] == 0x00012345
        assert scripts[1][1]['AshPile'] == 0x00101048
        assert abs(scripts[1][1]['DeathAnimSeconds'] - 1.25) < 1e-6
        # every byte accounted for -- a short read here means a corrupt VMAD
        assert consumed == len(both)

    def test_append_to_empty_builds_one(self):
        from script_convert.pipeline import append_vmad_object_script
        only = append_vmad_object_script(
            b'', 'TES4_GhostDissolve',
            object_props={'AshPile': 0x00101048})
        scripts, consumed = self._parse(only)
        assert [n for n, _ in scripts] == ['TES4_GhostDissolve']
        assert consumed == len(only)


# ---------------------------------------------------------------------------
# Swim-prefixed equip clips, the water-native promotion, and pinning a
# ---------------------------------------------------------------------------

FISH_DIR = os.path.join(REPO, 'export', 'Oblivion.esm', 'meshes',
                        'creatures', 'slaughterfish')
needs_fish = pytest.mark.skipif(
    not os.path.exists(os.path.join(
        FISH_DIR, 'swimhandtohandattackequip.kf')),
    reason='Oblivion slaughterfish export assets missing')


@needs_fish
class TestSwimEquipClips:
    """A water creature spells its whole clip set with a `swim` prefix.

    The slaughterfish was the ONLY creature in a 235-folder census with no
    equip stance at all: EQUIP_STANCES listed no swim spellings, so the equip
    claim missed and the attack sweep stole the clips on its bare
    `'attack' in name` test -- filing Equip and Unequip as two of its five
    attacks.  Their own NiControllerSequence names are literally 'Equip' and
    'Unequip', which is the authored proof they are not attacks.
    """

    def test_sequence_names_confirm_the_classification(self):
        # the authored indicator: the clips say what they are
        for stem, seq in (('swimhandtohandattackequip', 'Equip'),
                          ('swimhandtohandattackunequip', 'Unequip')):
            c = decode_kf(os.path.join(FISH_DIR, stem + '.kf'))
            c = c[0] if isinstance(c, list) else c
            assert c.name == seq, (stem, c.name)


# ---------------------------------------------------------------------------
# Ragdoll bone <-> rigid body bijection, and the engine's ORDERING contract
# ---------------------------------------------------------------------------


ASHVAMP_DIR = os.path.join(REPO, 'export', 'Morrowind_ob.esm', 'meshes',
                           'morroblivion', 'creatures', 'sixthhouse',
                           'ashvampire')


@needs_assets
class TestAccumBindPoseLeak:
    """The accum bone flattens to its authored frame-0 pose, never identity.

    See: docs/commentary/asset_convert_falloutnv.md#accum-root-identity
    """

    @pytest.mark.parametrize('kf,yaw', [('turnleft.kf', 54.18),
                                        ('stagger.kf', 67.11),
                                        ('idle.kf', 54.18)])
    def test_accum_rotation_flattens_to_first_sample(self, kf, yaw):
        """The accum track ends static at the source's authored `yaw`."""
        from asset_convert.havok.kf_decode import split_root_motion
        path = os.path.join(ASHVAMP_DIR, kf)
        if not os.path.exists(path):
            pytest.skip('ash vampire not exported')
        clip = decode_kf(path)[0]
        pre = {t.bone: np.array(t.rotations[0], copy=True)
               for t in clip.tracks if t.rotations is not None}
        motion = split_root_motion(clip)
        assert motion is not None
        w, x, y, z = pre[motion['bone']]
        got = np.degrees(np.arctan2(2 * (w * z + x * y),
                                    1 - 2 * (y * y + z * z)))
        assert abs(got) == pytest.approx(yaw, abs=0.1)
        for t in clip.tracks:
            if t.bone == motion['bone']:
                assert t.rotations == pytest.approx(
                    np.tile(pre[t.bone], (len(clip.times), 1)))

    def test_accum_translation_is_preserved(self):
        """Flattening the rotation must not disturb the accum height."""
        from asset_convert.havok.kf_decode import split_root_motion
        path = os.path.join(ASHVAMP_DIR, 'turnleft.kf')
        if not os.path.exists(path):
            pytest.skip('ash vampire not exported')
        clip = decode_kf(path)[0]
        pre = {t.bone: np.array(t.translations[0], copy=True)
               for t in clip.tracks if t.translations is not None}
        motion = split_root_motion(clip)
        for t in clip.tracks:
            if t.bone == motion['bone'] and t.translations is not None:
                assert t.translations[0] == pytest.approx(pre[t.bone])
