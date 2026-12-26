import csv,json,tempfile,unittest
from pathlib import Path
import cv2,numpy as np
from cpp_tracker.core import *
from cpp_tracker.capture import append_live_sample

class CoreTests(unittest.TestCase):
 def setUp(self):
  self.zones=[Zone('Striped',0,0,100,100),Zone('Gray',100,0,200,100)]
 def test_half_open_shared_border(self):
  self.assertEqual(zone_at((99.999,50),self.zones),'Striped')
  self.assertEqual(zone_at((100,50),self.zones),'Gray')
  self.assertEqual(zone_at((200,50),self.zones),'Outside')
  self.assertEqual(zone_at(None,self.zones),'Untracked')
 def test_reject_overlap_and_names(self):
  validate_zones(self.zones,200,100)
  with self.assertRaises(ValueError):validate_zones([self.zones[0],Zone('Gray',99,0,200,100)],200,100)
  with self.assertRaises(ValueError):Zone('Untracked',0,0,10,10).validate(200,100)
 def test_fractional_intervals_no_time_lost(self):
  rows=[Sample(.125,.3,10,10,'Striped'),Sample(.3,.4,10,10,'Striped'),Sample(.4,.6,None,None,'Untracked'),Sample(.6,1.0125,150,10,'Gray')]
  visits=visits_from_samples(rows)
  self.assertEqual(len(visits),3)
  self.assertAlmostEqual(sum(v.duration for v in visits),.8875)
  self.assertEqual(visits[0].end,.4)
 def test_gap_not_merged(self):
  self.assertEqual(len(visits_from_samples([Sample(0,1,0,0,'Striped'),Sample(2,3,0,0,'Striped')])),2)
 def test_stationary_detection_does_not_disappear(self):
  frame=np.full((100,200,3),40,np.uint8)
  cv2.ellipse(frame,(50,50),(20,10),0,0,360,(220,220,220),-1)
  cv2.line(frame,(30,50),(5,65),(220,220,220),2)
  d=Detector(TrackingSettings(min_area=100,max_area=1500),self.zones,frame.shape)
  for _ in range(40):
   result=d.detect(frame);self.assertIsNotNone(result.center)
   self.assertLess(abs(result.center[0]-50),1)
 def test_dark_and_background(self):
  bg=np.full((100,200,3),210,np.uint8);f=bg.copy();cv2.circle(f,(150,50),15,(20,20,20),-1)
  for mode in ('dark','background'):
   d=Detector(TrackingSettings(mode,80,100,1500),self.zones,f.shape,bg).detect(f)
   self.assertAlmostEqual(d.center[0],150,delta=.2)
 def test_ambiguous_candidates_flagged(self):
  f=np.zeros((100,200,3),np.uint8)
  cv2.circle(f,(50,50),15,(255,255,255),-1);cv2.circle(f,(150,50),15,(255,255,255),-1)
  d=Detector(TrackingSettings(min_area=100,max_area=1500),self.zones,f.shape).detect(f)
  self.assertIsNone(d.center);self.assertIn('Multiple',d.reason)
 def test_live_capture_gap_is_untracked(self):
  rows=[];append_live_sample(rows,1,2.2,Detection((30,30),400,'Detected'),self.zones,.5)
  self.assertEqual([s.zone for s in rows],['Striped','Untracked'])
  self.assertAlmostEqual(rows[-1].end,2.2);self.assertAlmostEqual(rows[-1].end-rows[-1].start,.7)
 def test_time_parser(self):
  self.assertEqual(parse_time('20:00'),1200)
  self.assertEqual(parse_time('00:02:03.5'),123.5)
  for s in ('NaN','-5','1:99','a','1:2:3:4'):
   with self.assertRaises(ValueError):parse_time(s)
  self.assertEqual(timecode(59.9996),'00:01:00.000')
 def test_csv_totals_export(self):
  rows=[Sample(5,6,20,30,'Striped'),Sample(6,8,None,None,'Untracked')]
  with tempfile.TemporaryDirectory() as td:
   export_results(td,rows,self.zones,{'source_video':'demo.mp4'})
   meta=json.loads((Path(td)/'session.json').read_text())
   self.assertEqual(meta['analyzed_seconds'],3)
   with (Path(td)/'visits.csv').open(encoding='utf-8-sig') as f:data=list(csv.DictReader(f))
   self.assertEqual(float(data[0]['start_session_s']),0)
   self.assertEqual(float(data[1]['duration_s']),2)

if __name__=='__main__':unittest.main()
