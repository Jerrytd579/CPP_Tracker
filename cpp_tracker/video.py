"""Video decoding with presentation timestamps, including variable-frame-rate input."""
from __future__ import annotations
from pathlib import Path
from dataclasses import dataclass
import math
import json
import av
import cv2
from .core import Sample, Detector, zone_at, validate_zones

@dataclass
class VideoInfo:
    path: str
    width: int
    height: int
    duration: float
    fps: float


def probe(path):
    with av.open(str(path)) as c:
        if not c.streams.video:
            raise ValueError('This file has no video stream.')
        s=c.streams.video[0]
        fps=float(s.average_rate or s.guessed_rate or 30)
        duration=float(s.duration*s.time_base) if s.duration else float(c.duration or 0)/av.time_base
        if not math.isfinite(duration) or duration<=0:
            raise ValueError('The video does not report a duration. Remux or convert it to MP4 first.')
        return VideoInfo(str(Path(path).resolve()),s.width,s.height,duration,fps)


class VideoReader:
    def __init__(self,path,start=0):
        self.container=av.open(str(path))
        self.stream=self.container.streams.video[0]
        self.stream.thread_type='AUTO'
        self.base=float((self.stream.start_time or 0)*self.stream.time_base)
        self.step=1/float(self.stream.average_rate or self.stream.guessed_rate or 30)
        if start>0:
            self.container.seek(int((self.base+max(0,start-1))/self.stream.time_base),stream=self.stream,backward=True)
        self.decoder=iter(self.container.decode(self.stream))

    def __iter__(self):
        previous=-float('inf')
        for frame in self.decoder:
            if frame.pts is None:
                raise ValueError('Video frames lack timestamps. Convert to a timestamped MP4 and retry.')
            t=float(frame.pts*frame.time_base)-self.base
            if t<=previous:
                raise ValueError('Video timestamps are not strictly increasing.')
            previous=t
            duration=float(frame.duration*frame.time_base) if getattr(frame,'duration',0) else self.step
            yield t,frame.to_ndarray(format='bgr24'),duration

    def close(self):
        self.container.close()


def read_frame(path,when=0):
    reader=VideoReader(path,when)
    last=None
    try:
        for t,frame,_ in reader:
            if t>when+1e-7:
                return last if last is not None else (t,frame)
            last=(t,frame)
        if last is None:
            raise ValueError('Could not decode a frame.')
        return last
    finally:
        reader.close()


def analyze(path,zones,settings,start,end,background=None,progress=None,cancel=None):
    info=probe(path)
    validate_zones(zones,info.width,info.height)
    if not 0 <= start < end:
        raise ValueError('End time must be later than start time; both are video timestamps.')
    if start>=info.duration:
        raise ValueError('Start time is beyond the video.')
    requested_end=end
    end=min(end,info.duration)
    detector=Detector(settings,zones,(info.height,info.width),background)
    samples=[]
    reader=VideoReader(path,start)
    cancelled=False
    previous=None
    count=0
    def add(t,frame,stop):
        nonlocal count
        a,b=max(start,t),min(end,stop)
        if b<=a:
            return
        d=detector.detect(frame)
        xy=d.center or (None,None)
        samples.append(Sample(a,b,*xy,zone_at(d.center,zones),d.area,d.reason))
        count+=1
        if progress and (count%10==0 or b>=end):
            progress((b-start)/(end-start),frame,d,b)
    try:
        for t,frame,duration in reader:
            if cancel and cancel():
                cancelled=True
                break
            if previous is not None:
                add(previous[0],previous[1],t)
            if t>=end-1e-9:
                previous=None
                break
            previous=(t,frame,duration)
        if previous is not None and not cancelled:
            add(previous[0],previous[1],previous[0]+previous[2])
    finally:
        reader.close()
    if not samples and not cancelled:
        raise ValueError('No decodable video frames in the chosen interval.')
    # Do not invent occupancy before the first available presentation timestamp.
    if samples and samples[0].start>start+1e-6:
        samples.insert(0,Sample(start,samples[0].start,None,None,'Untracked',0,'No frame before first timestamp'))
    gaps=read_capture_gaps(path)
    if gaps:
        samples=apply_capture_gaps(samples,gaps)
    return samples, {'source_video':str(Path(path).resolve()),'requested_start_s':start,
                     'requested_end_s':requested_end,'effective_end_s':end,'capture_gaps':gaps,'completed':not cancelled and bool(samples) and samples[-1].end>=end-1e-4,
                     'cancelled':cancelled,'timing':'Video presentation timestamps (PTS)',
                     'width':info.width,'height':info.height,'nominal_fps':info.fps}


def read_capture_gaps(path):
    sidecar=Path(path).parent/Path(path).stem/'session.json'
    if not sidecar.is_file():
        return []
    try:
        meta=json.loads(sidecar.read_text(encoding='utf-8'))
        if meta.get('timing')!='Monotonic acquisition clock, encoded as video PTS':
            return []
        gaps=meta.get('capture_gaps',[])
        for a,b in gaps:
            if not (math.isfinite(a) and math.isfinite(b) and 0<=a<b):
                raise ValueError('Invalid capture gap in session sidecar.')
        return sorted(gaps)
    except (ValueError,TypeError) as e:
        raise ValueError('Could not read camera timing sidecar: '+str(e)) from e


def apply_capture_gaps(samples,gaps):
    result=[]
    for s in samples:
        cuts={s.start,s.end}
        relevant=[(a,b) for a,b in gaps if a<s.end and b>s.start]
        for a,b in relevant:
            cuts.add(max(s.start,a));cuts.add(min(s.end,b))
        cuts=sorted(cuts)
        for a,b in zip(cuts,cuts[1:]):
            if any(x<=a+1e-9 and b<=y+1e-9 for x,y in relevant):
                result.append(Sample(a,b,None,None,'Untracked',0,'Camera capture gap'))
            else:
                result.append(Sample(a,b,s.x,s.y,s.zone,s.area,s.reason))
    return result
