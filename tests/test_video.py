import tempfile,unittest,json
from pathlib import Path
import cv2,numpy as np
from cpp_tracker.capture import TimestampWriter
from cpp_tracker.core import Zone,TrackingSettings,visits_from_samples
from cpp_tracker.video import analyze,probe,read_frame,VideoReader

class VideoTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.path=Path(self.tmp.name)/'vfr.mp4'
  self.zones=[Zone('Striped',0,0,100,100),Zone('Gray',100,0,200,100)]
  self.settings=TrackingSettings('light',155,100,3000,5)
  w=TimestampWriter(self.path,200,100)
  self.timestamps=[0,.1,.2,.7,.8,1.1]
  for i,(a,b) in enumerate(zip(self.timestamps,self.timestamps[1:])):
   f=np.full((100,200,3),40,np.uint8)
   cv2.ellipse(f,(50 if a<.7 else 150,50),(20,10),0,0,360,(220,220,220),-1)
   w.write(f,a,b)
  w.close()
 def tearDown(self):self.tmp.cleanup()
 def test_vfr_pts_and_final_duration(self):
  info=probe(self.path);self.assertAlmostEqual(info.duration,1.1,places=3)
  r=VideoReader(self.path)
  try:actual=[t for t,_,_ in r]
  finally:r.close()
  np.testing.assert_allclose(actual,self.timestamps[:-1],atol=1e-6)
 def test_cropped_occupancy_uses_pts(self):
  rows,meta=analyze(self.path,self.zones,self.settings,.15,.95)
  visits=visits_from_samples(rows)
  self.assertEqual([v.zone for v in visits],['Striped','Gray'])
  self.assertAlmostEqual(visits[0].duration,.55,places=5)
  self.assertAlmostEqual(visits[1].duration,.25,places=5)
  self.assertTrue(meta['completed'])
  self.assertAlmostEqual(sum(v.duration for v in visits),.8)
 def test_end_clamped_to_real_file(self):
  rows,meta=analyze(self.path,self.zones,self.settings,0,1200)
  self.assertAlmostEqual(rows[-1].end,1.1,places=3)
  self.assertTrue(meta['completed'])
 def test_seek_picks_frame_covering_timestamp(self):
  t,f=read_frame(self.path,.65);self.assertAlmostEqual(t,.2)
 def test_cancel_is_marked_partial(self):
  calls=[0]
  def cancel():calls[0]+=1;return calls[0]>3
  rows,meta=analyze(self.path,self.zones,self.settings,0,1.1,cancel=cancel)
  self.assertTrue(meta['cancelled']);self.assertFalse(meta['completed'])
  self.assertLess(rows[-1].end,1.1)
 def test_camera_sidecar_preserves_untracked_gaps_on_reanalysis(self):
  sidecar=self.path.parent/self.path.stem;sidecar.mkdir()
  (sidecar/'session.json').write_text(json.dumps({'timing':'Monotonic acquisition clock, encoded as video PTS','capture_gaps':[[.35,.6]]}))
  rows,meta=analyze(self.path,self.zones,self.settings,.15,.95)
  self.assertAlmostEqual(sum(s.end-s.start for s in rows if s.zone=='Untracked'),.25)
  self.assertAlmostEqual(sum(s.end-s.start for s in rows),.8)
 def test_invalid_crop(self):
  for a,b in [(2,3),(.9,.5),(-1,.5)]:
   with self.assertRaises(ValueError):analyze(self.path,self.zones,self.settings,a,b)

if __name__=='__main__':unittest.main()
