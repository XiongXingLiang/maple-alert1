"""Local map presence detection and explicitly armed Windows shutdown ownership."""
import math
import os
from pathlib import Path
import subprocess
import sys
import time

MAP_THRESHOLD = 0.94
ASSETS = Path(__file__).resolve().parent / 'assets'
SCALES = (.75, .875, 1., 1.125, 1.25, 1.5, 1.75, 2.)


def load_map_variants():
    import cv2
    import numpy as np
    reference = cv2.imdecode(np.fromfile(str(ASSETS / 'map-forest-reference.png'), dtype=np.uint8), cv2.IMREAD_GRAYSCALE)
    if reference is None:
        raise ValueError('地图识别模板缺失或损坏。')
    boxes = ((47,44,101,62), (5,71,167,178))
    variants = []
    for scale in SCALES:
        # Resize the shared reference before cropping. This preserves subpixel
        # sampling phase for tiny text and the anchors' relative positions.
        full = cv2.GaussianBlur(cv2.resize(reference, None, fx=scale, fy=scale), (3,3), .6)
        anchors, origins = [], []
        for x1,y1,x2,y2 in boxes:
            x1,y1,x2,y2 = [round(v*scale) for v in (x1,y1,x2,y2)]
            anchors.append(full[y1:y2,x1:x2].copy())
            origins.append((x1,y1))
        title,layout = anchors
        offset = (origins[1][0]-origins[0][0], origins[1][1]-origins[0][1])
        variants.append((title,layout,offset,scale))
    return variants


def map_score(frame, variants):
    """Require map-name and minimap layout at the same location and scale."""
    import cv2
    import numpy as np
    gray = cv2.GaussianBlur(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY), (3, 3), .6)
    best = 0.
    for title, layout, (dx, dy), scale in variants:
        th, tw = title.shape
        lh, lw = layout.shape
        if max(th, lh) > gray.shape[0] or max(tw, lw) > gray.shape[1]:
            continue
        scores = cv2.matchTemplate(gray, title, cv2.TM_CCOEFF_NORMED)
        scores = np.nan_to_num(scores, nan=-1., posinf=-1., neginf=-1.)
        for _ in range(3):
            _, confidence, _, (x, y) = cv2.minMaxLoc(scores)
            if confidence <= best:
                break
            tolerance = max(2, round(2 * scale))
            expected_x, expected_y = x + dx, y + dy
            if expected_x >= -tolerance and expected_y >= -tolerance:
                x1, y1 = max(0, expected_x - tolerance), max(0, expected_y - tolerance)
                x2 = min(gray.shape[1], expected_x + lw + tolerance)
                y2 = min(gray.shape[0], expected_y + lh + tolerance)
                if x2 - x1 >= lw and y2 - y1 >= lh:
                    other = float(cv2.minMaxLoc(cv2.matchTemplate(gray[y1:y2, x1:x2], layout, cv2.TM_CCOEFF_NORMED))[1])
                    if np.isfinite(other):
                        best = max(best, min(confidence, other))
            scores[max(0, y-th//2):y+th//2+1, max(0, x-tw//2):x+tw//2+1] = -1
        if best >= .995:
            break
    return float(best)



class MapConfirmation:
    def __init__(self, hold_seconds=2., max_gap=1.5):
        self.hold_seconds, self.max_gap = hold_seconds, max_gap
        self.reset()

    def reset(self):
        self.since = self.last = None
        self.samples = 0
        self.fired = False

    def update(self, matched, now):
        if not matched:
            self.reset()
            return False
        if self.last is not None and now - self.last > self.max_gap:
            self.reset()
        if self.since is None:
            self.since = now
        self.last = now
        self.samples += 1
        if not self.fired and self.samples >= 3 and now-self.since >= self.hold_seconds:
            self.fired = True
            return True
        return False


class ShutdownController:
    """No command runs at construction; tests always supply a fake runner."""
    def __init__(self, runner=None, platform=None, clock=None):
        self.runner = runner or subprocess.run
        self.platform = sys.platform if platform is None else platform
        self.clock = clock or time.monotonic
        self.pending = False
        self.deadline = None

    def _command(self, *arguments):
        if self.platform != 'win32':
            raise RuntimeError('自动关机仅支持 Windows。')
        executable = str(Path(os.environ.get('SystemRoot', r'C:\Windows')) / 'System32' / 'shutdown.exe')
        return self.runner([executable, *arguments], capture_output=True, text=True,
                           timeout=8, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))

    def schedule(self):
        if self.pending:
            return False
        started = self.clock()
        try:
            result = self._command('/s', '/f', '/t', '60')
        except subprocess.TimeoutExpired as exc:
            # The OS may already have accepted the request. Keep cancellation available.
            self.pending, self.deadline = True, started+60
            raise RuntimeError('关机命令响应超时，状态未知。请立即点击取消关机。') from exc
        if result.returncode:
            raise RuntimeError('无法启动关机倒计时：' + (result.stderr or result.stdout or str(result.returncode)).strip())
        self.pending, self.deadline = True, started+60
        return True

    def cancel(self):
        if not self.pending:
            return False
        result = self._command('/a')
        if result.returncode:
            raise RuntimeError('取消关机未成功：' + (result.stderr or result.stdout or str(result.returncode)).strip())
        self.pending, self.deadline = False, None
        return True

    def remaining(self):
        return max(0, math.ceil(self.deadline-self.clock())) if self.pending else None
