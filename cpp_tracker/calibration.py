"""Pixel measurements and room-edge snapping, independent of the GUI."""
from __future__ import annotations
from dataclasses import dataclass
import math
import cv2
import numpy as np

@dataclass
class IntensitySample:
    mean: float
    median: float
    minimum: int
    maximum: int
    p10: float
    p90: float
    pixels: int
    rect: tuple[int,int,int,int]
    raw_mean: float
    raw_median: float
    mode: str


def measure_intensity(frame, rect, mode='light', background=None):
    """Measure original BGR pixels, never overlays or the displayed binary mask."""
    h,w=frame.shape[:2]
    x1,y1,x2,y2=rect
    if not all(math.isfinite(float(v)) for v in rect):
        raise ValueError('Select an area inside the video.')
    a=max(0,min(w-1,math.floor(min(x1,x2))))
    b=max(0,min(h-1,math.floor(min(y1,y2))))
    c=max(a+1,min(w,math.ceil(max(x1,x2))))
    d=max(b+1,min(h,math.ceil(max(y1,y2))))
    raw=cv2.cvtColor(frame,cv2.COLOR_BGR2GRAY)[b:d,a:c]
    values=raw
    if mode=='background':
        if background is None or background.shape[:2]!=(h,w):
            raise ValueError('Load a matching empty-arena image before sampling brightness changes.')
        bg=cv2.cvtColor(background,cv2.COLOR_BGR2GRAY)[b:d,a:c]
        values=cv2.absdiff(raw,bg)
    elif mode not in ('light','dark'):
        raise ValueError('Unknown detection method.')
    return IntensitySample(float(values.mean()),float(np.median(values)),int(values.min()),int(values.max()),
                           float(np.percentile(values,10)),float(np.percentile(values,90)),int(values.size),
                           (a,b,c,d),float(raw.mean()),float(np.median(raw)),mode)


def suggest_threshold(rat, floor, mode):
    """A sample-based starting cutoff, with an overlap indication, not an accuracy score."""
    if rat.mode!=mode or floor.mode!=mode:
        raise ValueError('Sample the rat and floor again for this detection method.')
    if mode=='dark':
        if rat.median>=floor.median:
            raise ValueError('The sampled rat is not darker than the floor. Check the method and sample areas.')
        low,high=rat.p90,floor.p10
    else:
        if rat.median<=floor.median:
            raise ValueError('The sampled rat is not brighter than the floor. Check the method and sample areas.' if mode=='light' else 'The rat sample does not differ more from the reference than the floor sample. Check both areas.')
        low,high=floor.p90,rat.p10
    overlap=low>=high
    cutoff=(rat.median+floor.median)/2 if overlap else (low+high)/2
    return max(1,min(254,int(math.floor(cutoff)))),overlap


def snap_rectangle(rect, zones, tolerance):
    """Return a snapped rectangle and its guides, in original video coordinates."""
    x1, y1, x2, y2 = map(float, rect)
    left, right = sorted((x1, x2))
    top, bottom = sorted((y1, y2))
    original = (left, top, right, bottom)
    neighbors = [z for z in zones if left <= z.x2 + tolerance and right >= z.x1 - tolerance
                 and top <= z.y2 + tolerance and bottom >= z.y1 - tolerance]
    if not neighbors or tolerance <= 0:
        return original, []
    x_edges = sorted({value for z in neighbors for value in (z.x1, z.x2)})
    y_edges = sorted({value for z in neighbors for value in (z.y1, z.y2)})
    result = list(original)
    guides = []
    for axis, first, last, edges in [('x', 0, 2, x_edges), ('y', 1, 3, y_edges)]:
        candidates = []
        for i in (first, last):
            nearest = min(edges, key=lambda value: abs(value - original[i]))
            if abs(nearest - original[i]) <= tolerance:
                result[i] = nearest
                candidates.append((axis, nearest))
        # Keep a small drag from collapsing to a zero-width or zero-height room.
        if result[last] - result[first] < 5:
            result[first], result[last] = original[first], original[last]
        else:
            guides.extend(candidates)
    return tuple(result), list(dict.fromkeys(guides))
