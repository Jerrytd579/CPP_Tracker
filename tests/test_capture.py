"""End-to-end capture with a deterministic fake camera; no hardware required."""
import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import tempfile,time,unittest,threading
from pathlib import Path
from unittest.mock import patch
import cv2,numpy as np
from PySide6.QtWidgets import QApplication
from cpp_tracker.capture import CameraWorker
from cpp_tracker.core import Zone,TrackingSettings
from cpp_tracker.video import probe

class FakeCamera:
 def __init__(self,*args):self.open=True;self.count=0
 def isOpened(self):return self.open
 def set(self,*args):return True
 def read(self):
  time.sleep(.015);self.count+=1
  f=np.full((100,200,3),40,np.uint8)
  cv2.ellipse(f,(50,50),(20,10),0,0,360,(220,220,220),-1)
  return True,f
 def release(self):self.open=False

class CaptureTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])
 def test_auto_stop_exact_duration_and_export(self):
  with tempfile.TemporaryDirectory() as td,patch('cpp_tracker.capture.cv2.VideoCapture',FakeCamera):
   w=CameraWorker(0);done=[];errors=[]
   w.recording_done.connect(lambda *x:done.append(x));w.error.connect(errors.append)
   path=Path(td)/'live.mp4'
   w.start_recording(path,[Zone('Striped',0,0,100,100),Zone('Gray',100,0,200,100)],TrackingSettings('light',155,100,3000,5),.24,None)
   w.start();deadline=time.monotonic()+4
   while not done and not errors and time.monotonic()<deadline:
    self.app.processEvents();time.sleep(.005)
   w.request_shutdown();w.wait(2000);self.app.processEvents()
   self.assertFalse(w.isRunning());self.assertEqual(errors,[]);self.assertEqual(len(done),1)
   rows,meta,path=done[0]
   self.assertEqual(meta['stop_reason'],'Duration reached');self.assertTrue(meta['completed'])
   self.assertEqual(rows[0].start,0);self.assertAlmostEqual(rows[-1].end,.24,places=6)
   self.assertAlmostEqual(sum(s.end-s.start for s in rows),.24,places=6)
   self.assertAlmostEqual(probe(path).duration,.24,places=3)
   for name in ('visits.csv','frames.csv','summary.csv','session.json'):self.assertTrue((Path(td)/'live'/name).is_file())

 def test_deadline_closes_file_even_if_camera_read_stalls(self):
  release=threading.Event()
  class StalledCamera(FakeCamera):
   def read(self):
    if self.count>=2:release.wait(3)
    return super().read()
  with tempfile.TemporaryDirectory() as td,patch('cpp_tracker.capture.cv2.VideoCapture',StalledCamera):
   worker=CameraWorker(0);done=[];errors=[]
   worker.recording_done.connect(lambda *x:done.append(x));worker.error.connect(errors.append)
   worker.start_recording(Path(td)/'stall.mp4',[Zone('Striped',0,0,100,100),Zone('Gray',100,0,200,100)],TrackingSettings('light',155,100,3000,5),.65,None)
   worker.start();deadline=time.monotonic()+1.8
   try:
    while not done and time.monotonic()<deadline:self.app.processEvents();time.sleep(.005)
    self.assertTrue(done,'A blocked camera prevented the recording deadline from closing the file')
    self.assertFalse(errors)
    rows,meta,path=done[0]
    self.assertAlmostEqual(rows[-1].end,.65)
    self.assertTrue(any(s.reason=='Camera capture gap' for s in rows))
    self.assertTrue(meta['capture_gaps'])
    self.assertAlmostEqual(probe(path).duration,.65,places=3)
   finally:
    release.set();worker.request_shutdown();worker.wait(2000);self.app.processEvents()

if __name__=='__main__':unittest.main()
