import subprocess
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from map_shutdown import MapConfirmation, ShutdownController, load_map_variants, map_score, MAP_THRESHOLD


class ConfirmationTest(unittest.TestCase):
    def test_continuous_two_seconds_and_one_event(self):
        gate=MapConfirmation()
        self.assertEqual([gate.update(True,t) for t in [0,.5,1,1.5,2,2.5,3]], [False,False,False,False,True,False,False])

    def test_one_frame_or_two_sparse_frames_do_not_trigger(self):
        gate=MapConfirmation()
        self.assertFalse(gate.update(True,0));self.assertFalse(gate.update(True,3))

    def test_mismatch_resets_confirmation(self):
        gate=MapConfirmation()
        for t in [0,.5,1]:self.assertFalse(gate.update(True,t))
        gate.update(False,1.5)
        self.assertFalse(gate.update(True,2));self.assertFalse(gate.update(True,3))
        self.assertTrue(gate.update(True,4))

    def test_capture_gap_resets_confirmation(self):
        gate=MapConfirmation()
        gate.update(True,0);gate.update(True,.5)
        self.assertFalse(gate.update(True,3));self.assertFalse(gate.update(True,3.5))


class ShutdownOwnershipTest(unittest.TestCase):
    def controller(self):
        runner=Mock(return_value=SimpleNamespace(returncode=0,stderr='',stdout=''))
        return ShutdownController(runner=runner,platform='win32',clock=lambda:100),runner

    def test_constructor_and_cancel_without_ownership_issue_no_command(self):
        c,run=self.controller()
        self.assertFalse(c.cancel());run.assert_not_called()

    def test_schedule_is_forced_sixty_seconds_without_sound_or_shell(self):
        c,run=self.controller();self.assertTrue(c.schedule())
        self.assertEqual(run.call_args.args[0][1:],['/s','/f','/t','60'])
        self.assertTrue(run.call_args.args[0][0].endswith('shutdown.exe'))
        self.assertNotIn('shell',run.call_args.kwargs)
        self.assertEqual(c.remaining(),60)

    def test_duplicate_detection_does_not_reset_timer_or_issue_command(self):
        c,run=self.controller();c.schedule();self.assertFalse(c.schedule())
        self.assertEqual(run.call_count,1)

    def test_owned_shutdown_can_cancel(self):
        c,run=self.controller();c.schedule();self.assertTrue(c.cancel())
        self.assertEqual(run.call_args.args[0][1:],['/a'])
        self.assertFalse(c.pending);self.assertIsNone(c.remaining())

    def test_schedule_failure_does_not_claim_pending(self):
        c,run=self.controller();run.return_value=SimpleNamespace(returncode=5,stderr='permission denied',stdout='')
        with self.assertRaises(RuntimeError):c.schedule()
        self.assertFalse(c.pending)

    def test_cancel_failure_preserves_cancelable_pending_state(self):
        c,run=self.controller();c.schedule();run.return_value=SimpleNamespace(returncode=5,stderr='failed',stdout='')
        with self.assertRaises(RuntimeError):c.cancel()
        self.assertTrue(c.pending)

    def test_schedule_timeout_retains_cancel_option(self):
        c,run=self.controller();run.side_effect=subprocess.TimeoutExpired('fake',8)
        with self.assertRaises(RuntimeError):c.schedule()
        self.assertTrue(c.pending)

    def test_non_windows_is_rejected_before_runner(self):
        run=Mock();c=ShutdownController(runner=run,platform='darwin')
        with self.assertRaises(RuntimeError):c.schedule()
        run.assert_not_called()

    def test_remaining_uses_clock_without_executing_more_commands(self):
        c,run=self.controller();c.schedule();c.clock=lambda:121.2
        self.assertEqual(c.remaining(),39);c.clock=lambda:166
        self.assertEqual(c.remaining(),0);self.assertEqual(run.call_count,1)


class MapDetectionTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import cv2,numpy as np
        cls.cv2,cls.np=cv2,np
        cls.reference=cv2.imdecode(np.fromfile(str(Path(__file__).parent/'assets/map-forest-reference.png'),dtype=np.uint8),cv2.IMREAD_COLOR)
        cls.variants=load_map_variants()

    def test_reference_matches(self):
        self.assertGreaterEqual(map_score(self.reference,self.variants),MAP_THRESHOLD)

    def test_supported_scaled_references(self):
        for scale in [.75,.875,1,1.125,1.25,1.5,1.75,2]:
            with self.subTest(scale=scale):
                image=self.cv2.resize(self.reference,None,fx=scale,fy=scale)
                self.assertGreaterEqual(map_score(image,self.variants),MAP_THRESHOLD)

    def test_title_without_map_layout_is_rejected(self):
        image=self.reference.copy();image[70:180,3:168]=0
        self.assertLess(map_score(image,self.variants),MAP_THRESHOLD)

    def test_map_layout_without_title_is_rejected(self):
        image=self.reference.copy();image[23:65,45:166]=0
        self.assertLess(map_score(image,self.variants),MAP_THRESHOLD)

    def test_blank_noise_and_other_layout_do_not_match(self):
        np=self.np
        for image in [np.zeros_like(self.reference),np.random.default_rng(2).integers(0,255,self.reference.shape,dtype=np.uint8),self.reference[:,::-1].copy()]:
            self.assertLess(map_score(image,self.variants),MAP_THRESHOLD)

    def test_player_marker_variation_still_matches(self):
        image=self.reference.copy()
        self.cv2.circle(image,(90,130),2,(0,255,255),-1)
        self.assertGreaterEqual(map_score(image,self.variants),MAP_THRESHOLD)


if __name__=='__main__':unittest.main()
