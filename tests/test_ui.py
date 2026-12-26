"""Exercise drawing, threaded analysis and interval playback with the offscreen Qt UI."""
import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import time,unittest
from unittest.mock import patch
from PySide6.QtWidgets import QApplication
from cpp_tracker.app import MainWindow

class UITests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])
 def setUp(self):self.w=MainWindow();self.w.show();self.app.processEvents();self.w.open_demo()
 def tearDown(self):
  self.w.pause()
  if self.w.worker and self.w.worker.isRunning():self.w.worker.cancelled=True;self.w.worker.wait(3000)
  self.w.close();self.app.processEvents()
 def test_demo_setup_and_threaded_analysis(self):
  self.assertEqual(len(self.w.zones),2);self.assertTrue(self.w.analyze_button.isEnabled())
  self.w.start_input.setText('13:59')
  self.w.start_input.setText('13.8');self.w.end_input.setText('14.4');self.w.run_analysis()
  deadline=time.monotonic()+5
  while self.w.worker.isRunning() and time.monotonic()<deadline:
   self.app.processEvents();time.sleep(.01)
  self.app.processEvents()
  self.assertTrue(self.w.metadata['completed']);self.assertEqual(len(self.w.visits),2)
  self.assertAlmostEqual(sum(v.duration for v in self.w.visits),.6)
  self.assertTrue(self.w.export_button.isEnabled())
  # Click the second visit, accelerate its wall clock, and ensure exact auto-pause.
  self.w.visit_clicked(1,0);v=self.w.visits[1]
  self.assertTrue(self.w.playing);self.assertEqual(self.w.play_start,v.start)
  self.w.anchor_clock-=2;self.w.play_tick()
  self.assertFalse(self.w.playing);self.assertEqual(self.w.when,v.end)
 def test_drawn_rectangle_uses_video_coordinates(self):
  self.w.zones=[]
  with patch('cpp_tracker.app.QInputDialog.getText',return_value=('A',True)):
   self.w.add_zone((80,82,640,638))
  with patch('cpp_tracker.app.QInputDialog.getText',return_value=('B',True)):
   self.w.add_zone((640,82,1200,638))
  self.assertEqual([z.name for z in self.w.zones],['A','B'])
  self.assertEqual(self.w.zones[1].x1,640)
 def test_setup_edit_invalidates_old_results(self):
  self.w.start_input.setText('0');self.w.end_input.setText('.2');self.w.run_analysis()
  deadline=time.monotonic()+5
  while self.w.worker.isRunning() and time.monotonic()<deadline:self.app.processEvents();time.sleep(.01)
  self.app.processEvents();self.assertTrue(self.w.samples)
  self.w.threshold.setValue(160);self.assertFalse(self.w.samples);self.assertEqual(self.w.table.rowCount(),0)

if __name__=='__main__':unittest.main()
