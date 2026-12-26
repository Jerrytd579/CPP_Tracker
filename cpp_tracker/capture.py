"""Camera acquisition in a worker thread; real elapsed time is preserved in MP4 PTS."""
from __future__ import annotations
import csv
from dataclasses import asdict
from fractions import Fraction
from pathlib import Path
import queue
import sys
import threading
import time
import av
import cv2
from PySide6.QtCore import QThread, Signal
from .core import Detector, Sample, zone_at, export_results

class TimestampWriter:
    def __init__(self,path,width,height):
        self.container=av.open(str(path),'w')
        self.stream=self.container.add_stream('libx264',rate=30)
        self.stream.width=width
        self.stream.height=height
        self.stream.pix_fmt='yuv420p'
        self.stream.time_base=Fraction(1,1000000)
        self.stream.codec_context.time_base=Fraction(1,1000000)
        self.stream.codec_context.max_b_frames=0
        self.stream.options={'preset':'ultrafast','crf':'18','tune':'zerolatency'}
        self.last_pts=-1
        self.closed=False

    def write(self,image,start,end):
        if end<=start:
            return
        frame=av.VideoFrame.from_ndarray(image,format='bgr24')
        pts=max(self.last_pts+1,round(start*1000000))
        frame.pts=pts
        frame.time_base=Fraction(1,1000000)
        frame.duration=max(1,round((end-start)*1000000))
        self.last_pts=pts
        for packet in self.stream.encode(frame):
            # With zero latency and no B frames each call emits this frame's packet.
            packet.duration=frame.duration
            self.container.mux(packet)

    def close(self):
        if not self.closed:
            for packet in self.stream.encode():
                self.container.mux(packet)
            self.container.close()
            self.closed=True


def append_live_sample(samples,t,end,detection,zones,max_gap):
    if end<=t:
        return
    known_end=min(end,t+max_gap)
    xy=detection.center or (None,None)
    samples.append(Sample(t,known_end,*xy,zone_at(detection.center,zones),detection.area,detection.reason))
    if known_end<end:
        samples.append(Sample(known_end,end,None,None,'Untracked',0,'Camera capture gap'))


class CameraWorker(QThread):
    frame_ready=Signal(object,float)
    stats=Signal(object)
    recording_started=Signal()
    recording_aborted=Signal()
    recording_done=Signal(object,object,str)
    error=Signal(str)
    def __init__(self,index):
        super().__init__()
        self.index=index
        self.commands=queue.SimpleQueue()
        self.shutdown=threading.Event()
        self.record=None
        self.last_preview=0

    def start_recording(self,path,zones,settings,duration,background,background_path=None):
        self.commands.put(('start', (path,zones,settings,duration,background,background_path)))

    def stop_recording(self):
        self.commands.put(('stop',None))

    def request_shutdown(self):
        self.shutdown.set()

    def _finish(self,now,reason):
        r=self.record
        if r is None:
            return
        self.record=None
        elapsed=min(r['duration'],max(0,now-r['origin']))
        if r['previous']:
            t,frame,d=r['previous']
            r['writer'].write(frame,t,elapsed)
            append_live_sample(r['samples'],t,elapsed,d,r['zones'],r['settings'].max_gap_s)
        r['writer'].close()
        metadata={'source_video':str(r['path'].resolve()),'requested_start_s':0,
                  'requested_end_s':r['duration'],'actual_end_s':elapsed,
                  'completed':reason=='Duration reached','stop_reason':reason,
                  'timing':'Monotonic acquisition clock, encoded as video PTS',
                  'tracking_settings':asdict(r['settings']),
                  'capture_gaps':[[s.start,s.end] for s in r['samples'] if s.reason=='Camera capture gap'],
                  'width':r['shape'][1],'height':r['shape'][0]}
        if r['settings'].mode == 'background':
            metadata['background_path'] = r['background_path']
        export_results(r['path'].parent/r['path'].stem,r['samples'],r['zones'],metadata)
        # Save capture gaps in a sidecar. Session review uses the original samples.
        self.recording_done.emit(r['samples'],metadata,str(r['path']))

    def run(self):
        # Acquisition is independent of encoding and the deadline. A stalled driver
        # must not prevent a recording from closing at its requested duration.
        frames=queue.Queue(maxsize=3)
        acquisition_stop=threading.Event()
        acquisition_errors=queue.SimpleQueue()
        def acquire():
            cap=None
            try:
                backend=cv2.CAP_DSHOW if sys.platform=='win32' else cv2.CAP_ANY
                cap=cv2.VideoCapture(self.index,backend)
                if not cap.isOpened():
                    raise RuntimeError(f'Could not open camera {self.index}. Close other camera apps or try another camera number.')
                cap.set(cv2.CAP_PROP_FRAME_WIDTH,1280)
                cap.set(cv2.CAP_PROP_FRAME_HEIGHT,720)
                while not acquisition_stop.is_set():
                    ok,frame=cap.read()
                    captured=time.monotonic()
                    if not ok:
                        raise RuntimeError('Camera stopped delivering frames.')
                    if frames.full():
                        try:frames.get_nowait()
                        except queue.Empty:pass
                    try:frames.put_nowait((captured,frame))
                    except queue.Full:pass
            except Exception as e:
                acquisition_errors.put(str(e))
            finally:
                if cap is not None:cap.release()
        producer=threading.Thread(target=acquire,daemon=True,name='CPP camera acquisition')
        producer.start()
        pending=None
        cutoff=0
        try:
            while not self.shutdown.is_set():
                while not self.commands.empty():
                    cmd,args=self.commands.get()
                    if cmd=='stop':
                        if pending is not None and self.record is None:
                            self.recording_aborted.emit()
                        pending=None
                        self._finish(time.monotonic(),'Stopped by user')
                    elif cmd=='start' and self.record is None:
                        pending=args;cutoff=time.monotonic()
                if self.record and time.monotonic()-self.record['origin']>=self.record['duration']:
                    self._finish(self.record['origin']+self.record['duration'],'Duration reached')
                if not acquisition_errors.empty():
                    self._finish(time.monotonic(),'Camera disconnected')
                    raise RuntimeError(acquisition_errors.get()+' Any completed capture was saved.')
                wait=.05
                if self.record:
                    wait=max(.001,min(wait,self.record['origin']+self.record['duration']-time.monotonic()))
                try:
                    now,frame=frames.get(timeout=wait)
                except queue.Empty:
                    continue
                if pending and now<cutoff:
                    continue
                if pending:
                    path,zones,settings,duration,bg,bg_path=pending
                    pending=None
                    h,w=frame.shape[:2]
                    if h%2 or w%2:
                        raise ValueError('Camera dimensions must be even for MP4. Choose a standard camera resolution.')
                    detector=Detector(settings,zones,frame.shape,bg)
                    self.record={'path':Path(path),'zones':zones,'settings':settings,'duration':duration,
                                 'origin':now,'writer':TimestampWriter(path,w,h),'samples':[],
                                 'detector':detector,'previous':None,'shape':frame.shape,
                                 'background_path':bg_path}
                    self.recording_started.emit()
                r=self.record
                if r:
                    t=now-r['origin']
                    if t>=r['duration']:
                        self._finish(r['origin']+r['duration'],'Duration reached')
                    else:
                        if r['previous']:
                            pt,pf,pd=r['previous']
                            r['writer'].write(pf,pt,t)
                            append_live_sample(r['samples'],pt,t,pd,r['zones'],r['settings'].max_gap_s)
                        d=r['detector'].detect(frame)
                        r['previous']=(t,frame,d)
                        if now-self.last_preview>=.1:
                            for sample in r['samples'][r.get('summarized',0):]:
                                saved=r.setdefault('totals',{})
                                saved[sample.zone]=saved.get(sample.zone,0)+sample.end-sample.start
                            r['summarized']=len(r['samples'])
                            self.stats.emit({'elapsed':t,'detection':d,'totals':dict(r.get('totals',{}))})
                if now-self.last_preview>=.1:
                    self.frame_ready.emit(frame,now)
                    self.last_preview=now
            self._finish(time.monotonic(),'Camera closed')
        except Exception as e:
            if self.record:
                try:self._finish(time.monotonic(),'Capture error: '+str(e))
                except Exception as save_error:self.error.emit('Could not finish saving recording: '+str(save_error))
            self.error.emit(str(e))
        finally:
            acquisition_stop.set()
            producer.join(timeout=.2)
