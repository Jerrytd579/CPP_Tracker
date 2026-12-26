"""Tracking, zone geometry and auditable interval accounting. No GUI dependency."""
from __future__ import annotations
from dataclasses import dataclass, asdict
from pathlib import Path
import csv
import json
import math
from collections import defaultdict
import cv2
import numpy as np
from . import __version__

RESERVED = {'Outside', 'Untracked', 'Ambiguous'}

@dataclass
class Zone:
    name: str
    x1: float
    y1: float
    x2: float
    y2: float

    def contains(self, x, y):
        # Half-open rectangles assign a shared border to exactly one side.
        return self.x1 <= x < self.x2 and self.y1 <= y < self.y2

    def validate(self, width, height):
        if not self.name.strip() or self.name in RESERVED:
            raise ValueError('Give each room a name other than Outside, Untracked or Ambiguous.')
        if not all(math.isfinite(v) for v in (self.x1,self.y1,self.x2,self.y2)):
            raise ValueError('Room coordinates must be finite numbers.')
        if not (0 <= self.x1 < self.x2 <= width and 0 <= self.y1 < self.y2 <= height):
            raise ValueError(f'Room "{self.name}" lies outside this video or has no area.')


def validate_zones(zones, width, height):
    if len(zones) < 2:
        raise ValueError('Draw at least two room rectangles.')
    if len({z.name for z in zones}) != len(zones):
        raise ValueError('Room names must be unique.')
    for z in zones:
        z.validate(width, height)
    for i, a in enumerate(zones):
        for b in zones[i+1:]:
            if max(a.x1,b.x1) < min(a.x2,b.x2) and max(a.y1,b.y1) < min(a.y2,b.y2):
                raise ValueError(f'Rooms "{a.name}" and "{b.name}" overlap. Redraw their boundaries.')


def zone_at(center, zones):
    if center is None:
        return 'Untracked'
    hits = [z.name for z in zones if z.contains(*center)]
    return hits[0] if len(hits) == 1 else ('Ambiguous' if hits else 'Outside')

@dataclass
class TrackingSettings:
    mode: str = 'light'
    threshold: int = 155
    min_area: int = 250
    max_area: int = 30000
    opening: int = 7
    ambiguity_ratio: float = .70
    max_gap_s: float = .5

    def validate(self):
        if self.mode not in ('light','dark','background'):
            raise ValueError('Unknown tracking mode.')
        if not 1 <= self.threshold <= 254 or not 0 < self.min_area < self.max_area:
            raise ValueError('Check threshold and body area limits.')
        if not 1 <= self.opening <= 51 or self.opening % 2 != 1:
            raise ValueError('Body filter size must be an odd number from 1 to 51.')
        if not 0 < self.ambiguity_ratio <= 1 or not self.max_gap_s > 0:
            raise ValueError('Invalid tracking settings.')

@dataclass
class Detection:
    center: tuple[float,float] | None
    area: float
    reason: str
    contour: object = None

class Detector:
    """Fixed-camera foreground segmentation; no habituating motion background."""
    def __init__(self, settings, zones, shape, background=None):
        settings.validate()
        self.settings = settings
        self.background = background
        self.mask = np.zeros(shape[:2], np.uint8)
        # Track the bounding arena, including any unassigned doorway between rooms.
        x1 = max(0, int(min(z.x1 for z in zones)))
        y1 = max(0, int(min(z.y1 for z in zones)))
        x2 = min(shape[1], int(math.ceil(max(z.x2 for z in zones))))
        y2 = min(shape[0], int(math.ceil(max(z.y2 for z in zones))))
        self.mask[y1:y2, x1:x2] = 255
        k = settings.opening
        self.kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(k,k))
        if settings.mode == 'background':
            if background is None or background.shape[:2] != shape[:2]:
                raise ValueError('Load an empty-arena image with the same size as the video.')
            self.bg_gray = cv2.cvtColor(background,cv2.COLOR_BGR2GRAY)
        self.last_mask = None

    def detect(self, frame):
        gray = cv2.cvtColor(frame,cv2.COLOR_BGR2GRAY)
        s = self.settings
        if s.mode == 'background':
            gray = cv2.absdiff(gray,self.bg_gray)
        kind = cv2.THRESH_BINARY_INV if s.mode == 'dark' else cv2.THRESH_BINARY
        mask = cv2.threshold(gray,s.threshold,255,kind)[1]
        mask = cv2.bitwise_and(mask,self.mask)
        mask = cv2.morphologyEx(mask,cv2.MORPH_OPEN,self.kernel)
        mask = cv2.morphologyEx(mask,cv2.MORPH_CLOSE,np.ones((3,3),np.uint8))
        self.last_mask = mask
        contours = cv2.findContours(mask,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)[0]
        valid = sorted([(cv2.contourArea(c),c) for c in contours
                        if s.min_area <= cv2.contourArea(c) <= s.max_area],
                       key=lambda p:p[0],reverse=True)
        if not valid:
            return Detection(None,0,'No body within area limits')
        if len(valid)>1 and valid[1][0] >= valid[0][0]*s.ambiguity_ratio:
            return Detection(None,valid[0][0],'Multiple similar-size objects')
        area, contour = valid[0]
        m = cv2.moments(contour)
        if m['m00'] <= 0:
            return Detection(None,area,'Empty body mask')
        return Detection((m['m10']/m['m00'],m['m01']/m['m00']),area,'Detected',contour)

@dataclass
class Sample:
    start: float
    end: float
    x: float | None
    y: float | None
    zone: str
    area: float = 0
    reason: str = 'Detected'

@dataclass
class Visit:
    start: float
    end: float
    zone: str
    @property
    def duration(self):
        return self.end-self.start


def visits_from_samples(samples):
    visits=[]
    for s in samples:
        if s.end <= s.start:
            continue
        if visits and visits[-1].zone == s.zone and abs(visits[-1].end-s.start)<1e-6:
            visits[-1].end=s.end
        else:
            visits.append(Visit(s.start,s.end,s.zone))
    return visits


def timecode(seconds):
    ms = max(0,int(round(seconds*1000)))
    h, ms=divmod(ms,3600000)
    m, ms=divmod(ms,60000)
    s, ms=divmod(ms,1000)
    return f'{h:02d}:{m:02d}:{s:02d}.{ms:03d}'


def parse_time(text):
    parts=text.strip().split(':')
    if len(parts)>3 or not all(parts):
        raise ValueError('Enter seconds, MM:SS or HH:MM:SS (for example 20:00).')
    try:
        nums=[float(p) for p in parts]
    except ValueError as e:
        raise ValueError('Enter a valid time such as 20:00 or 1200.') from e
    if any(not math.isfinite(n) or n<0 for n in nums):
        raise ValueError('Times must be finite and nonnegative.')
    if len(nums)>1 and any(n>=60 for n in nums[1:]):
        raise ValueError('Minutes/seconds after a colon must be less than 60.')
    value=0.0
    for n in nums:
        value=value*60+n
    return value


def export_results(directory, samples, zones, metadata):
    """Write a complete audit trail; no smoothing or hidden dropped intervals."""
    directory=Path(directory)
    directory.mkdir(parents=True,exist_ok=True)
    visits=visits_from_samples(samples)
    totals=defaultdict(float)
    for v in visits:
        totals[v.zone]+=v.duration
    total=sum(totals.values())
    with (directory/'visits.csv').open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.writer(f)
        w.writerow(['visit','zone','start_video_s','end_video_s','duration_s','start_timecode','end_timecode','start_session_s'])
        for i,v in enumerate(visits,1):
            w.writerow([i,v.zone,f'{v.start:.6f}',f'{v.end:.6f}',f'{v.duration:.6f}',timecode(v.start),timecode(v.end),f'{v.start-samples[0].start:.6f}'])
    with (directory/'frames.csv').open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.writer(f)
        w.writerow(['start_video_s','end_video_s','duration_s','center_x_px','center_y_px','zone','body_area_px2','status'])
        for s in samples:
            w.writerow([f'{s.start:.6f}',f'{s.end:.6f}',f'{s.end-s.start:.6f}', '' if s.x is None else f'{s.x:.3f}', '' if s.y is None else f'{s.y:.3f}',s.zone,f'{s.area:.2f}',s.reason])
    with (directory/'summary.csv').open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.writer(f)
        w.writerow(['zone','seconds','percent_of_analyzed_time','visits'])
        for label in [z.name for z in zones]+['Outside','Untracked','Ambiguous']:
            w.writerow([label,f'{totals[label]:.6f}',f'{(totals[label]/total*100 if total else 0):.4f}',sum(v.zone==label for v in visits)])
    payload={**metadata,'analyzed_seconds':total,'zones':[asdict(z) for z in zones],
             'totals_seconds':dict(totals),'interval_convention':'[start, end); video-relative seconds',
             'center_definition':'Centroid of segmented body after morphological opening; not pose-estimated anatomical center',
             'software_version':__version__}
    (directory/'session.json').write_text(json.dumps(payload,indent=2),encoding='utf-8')
    return directory
