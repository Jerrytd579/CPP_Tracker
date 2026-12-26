import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import tempfile,unittest
from dataclasses import asdict
from pathlib import Path
from unittest.mock import patch
import numpy as np
from PySide6.QtCore import Qt,QPoint,QPointF
from PySide6.QtGui import QPalette
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from cpp_tracker.app import MainWindow
from cpp_tracker.core import Zone,zone_at,parse_time,Sample,TrackingSettings,export_results

class ControlTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])
    def setUp(self):
        self.w=MainWindow();self.w.show();self.w.open_demo();self.app.processEvents()
    def tearDown(self):
        self.w.cancel_selection(redraw=False);self.w.pause();self.w.close();self.app.processEvents()

    def drag(self,a,b):
        canvas=self.w.canvas
        first=canvas.mapFromScene(QPointF(*a));last=canvas.mapFromScene(QPointF(*b))
        QTest.mousePress(canvas.viewport(),Qt.LeftButton,pos=first)
        QTest.mouseMove(canvas.viewport(),last)
        QTest.mouseRelease(canvas.viewport(),Qt.LeftButton,pos=last)
        self.app.processEvents()

    def test_mouse_sample_uses_original_frame_even_with_mask_and_overlays(self):
        self.w.frame=np.full((720,1280,3),80,np.uint8)
        self.w.frame[200:300,200:300]=180
        self.w.mask_check.setChecked(True);self.w.redraw()
        self.w.begin_sample('rat');self.drag((220,220),(280,280))
        self.assertEqual(self.w.rat_intensity.median,180)
        self.w.begin_sample('floor');self.drag((420,220),(480,280))
        self.assertEqual(self.w.floor_intensity.median,80)
        self.assertEqual(self.w.suggested_cutoff,130)
        self.w.apply_suggested_cutoff()
        self.assertEqual(self.w.threshold.value(),130);self.assertTrue(self.w.mask_check.isChecked())
        self.assertIsNone(self.w.sampling_target)

    def test_live_preview_is_frozen_for_sample_and_escape_restores_controls(self):
        self.w.frame=np.full((720,1280,3),80,np.uint8)
        self.w.begin_sample('floor')
        self.w.camera_frame(np.full((720,1280,3),220,np.uint8),1)
        self.w.finish_sample((0,0,10,10))
        self.assertEqual(self.w.floor_intensity.median,80)
        self.w.begin_sample('rat');self.w.canvas.setFocus();self.app.processEvents()
        QTest.keyClick(self.w.canvas,Qt.Key_Escape);self.app.processEvents()
        self.assertIsNone(self.w.sampling_target)
        self.assertTrue(self.w.analyze_button.isEnabled())

    def test_slider_click_jumps_and_exact_text_stays_exact(self):
        control=self.w.threshold;self.w.setup_tabs.setCurrentIndex(1);self.app.processEvents()
        control.setValue(20)
        QTest.mouseClick(control.slider,Qt.LeftButton,pos=QPoint(int(control.slider.width()*.8),control.slider.height()//2))
        self.assertGreater(control.value(),150)
        self.w.min_area.editor.setText('12345');self.w.min_area.from_text()
        self.assertEqual(self.w.min_area.value(),12345)
        self.w.opening.editor.setText('24');self.w.opening.from_text()
        self.assertEqual(self.w.opening.value(),25)
        self.w.max_area.setValue(100)
        self.assertLess(self.w.min_area.value(),self.w.max_area.value())

    def test_white_window_table_and_video_surround(self):
        self.assertEqual(self.w.palette().color(QPalette.Window).name(), '#ffffff')
        self.assertEqual(self.w.table.palette().color(QPalette.Base).name(), '#ffffff')
        self.assertGreater(self.w.canvas.backgroundBrush().color().lightness(), 225)

    def test_interval_sliders_and_typed_fractional_times(self):
        self.w.setup_tabs.setCurrentIndex(2)
        self.app.processEvents()
        self.assertEqual(self.w.end_time.slider.maximum(), 90000)
        self.w.end_input.setText('00:45.125')
        self.assertEqual(self.w.end_time.slider.value(), 45125)
        self.w.start_time.slider.setValue(80000)
        self.assertAlmostEqual(parse_time(self.w.start_input.text()),45.124)
        self.w.end_time.slider.setValue(1000)
        self.assertAlmostEqual(parse_time(self.w.end_input.text()),45.125)
        self.w.start_input.setText('12.345678')
        self.assertEqual(self.w.start_input.text(),'12.345678')
        self.assertEqual(self.w.start_time.slider.value(),12346)
        self.w.end_time.slider.setValue(90000)
        self.assertEqual(parse_time(self.w.end_input.text()),90)

    def test_live_duration_slider_and_manual_values_outside_initial_range(self):
        self.assertEqual(self.w.live_time.slider.value(),20)
        self.w.live_time.slider.setValue(26)
        self.assertEqual(parse_time(self.w.max_input.text()),1560)
        self.w.max_input.setText('01:32:05.2')
        self.assertAlmostEqual(parse_time(self.w.max_input.text()),5525.2)
        self.assertGreaterEqual(self.w.live_time.slider.maximum(),92)
        self.w.max_input.setText('0.25')
        self.assertEqual(parse_time(self.w.max_input.text()),.25)

    def test_old_session_can_be_reopened_snapped_and_analyzed_over_same_interval(self):
        zones = [Zone('Left',80,82,640,638), Zone('Right',646,82,1200,638)]
        settings = TrackingSettings('light',119,420,18321,13,.65,.45)
        rows = [Sample(12.25,12.65,642,320,'Outside',885,'Detected')]
        meta = {'source_video':self.w.path, 'tracking_settings':asdict(settings)}
        with tempfile.TemporaryDirectory() as td:
            export_results(td,rows,zones,meta)
            session=str(Path(td)/'session.json')
            with patch('cpp_tracker.app.QFileDialog.getOpenFileName',return_value=(session,'')):
                self.w.open_results()
            self.assertEqual(self.w.settings(),settings)
            self.assertAlmostEqual(parse_time(self.w.start_input.text()),12.25)
            self.assertAlmostEqual(parse_time(self.w.end_input.text()),12.65)
            self.assertEqual(self.w.visits[0].zone,'Outside')
            self.w.room_list.setCurrentRow(1)
            self.w.snap_selected_zone()
            self.assertEqual(self.w.zones[1].x1,640)
            self.w.run_analysis()
            self.w.worker.wait(5000)
            self.app.processEvents()
            self.assertAlmostEqual(sum(v.duration for v in self.w.visits),.4)

    def test_old_background_session_can_be_reviewed_and_reference_relinked(self):
        reference = Path(self.w.path).parent/'empty_arena.png'
        settings = TrackingSettings(mode='background',threshold=47)
        rows = [Sample(3.0,3.25,440,230,'Striped',800,'Detected')]
        meta = {'source_video':self.w.path, 'tracking_settings':asdict(settings)}
        with tempfile.TemporaryDirectory() as td:
            export_results(td,rows,self.w.zones,meta)
            with patch('cpp_tracker.app.QFileDialog.getOpenFileName', return_value=(str(Path(td)/'session.json'),'')):
                self.w.open_results()
            self.assertEqual(self.w.visits[0].zone,'Striped')
            self.assertIn('empty-arena',self.w.status.text())
            with patch.object(self.w,'error') as warning:
                self.w.run_analysis()
                warning.assert_called_once()
            self.assertEqual(len(self.w.visits),1)
            with patch('cpp_tracker.app.QFileDialog.getOpenFileName', return_value=(str(reference),'')):
                self.w.load_background()
            self.assertEqual(self.w.settings(),settings)
            self.assertIsNotNone(self.w.background)

    def test_drawing_snaps_shared_edge_and_outer_heights(self):
        self.w.zones=[Zone('Left',80,82,640,638)];self.w.update_rooms();self.w.redraw()
        self.w.begin_draw()
        with patch('cpp_tracker.app.QInputDialog.getText',return_value=('Right',True)):
            self.drag((647,88),(1200,631))
        right=self.w.zones[1]
        self.assertEqual((right.x1,right.y1,right.y2),(640,82,638))
        self.assertEqual(zone_at((640,360),self.w.zones),'Right')

    def test_snap_existing_undo_and_redraw_keep_room_name(self):
        self.w.zones=[Zone('Left',80,82,640,638),Zone('Right',646,85,1200,634)]
        self.w.update_rooms(1);self.w.redraw();self.w.snap_selected_zone()
        self.assertEqual(self.w.zones[1].x1,640)
        self.w.undo_zone_change();self.assertEqual(self.w.zones[1].x1,646)
        self.w.room_list.setCurrentRow(1);self.w.begin_redraw();self.drag((645,85),(1200,635))
        self.assertEqual(len(self.w.zones),2)
        self.assertEqual(self.w.zones[1].name,'Right');self.assertEqual(self.w.zones[1].x1,640)

    def test_snapping_can_be_disabled_and_saved_setup_restores_it(self):
        self.w.zones=[Zone('Left',80,82,640,638)];self.w.update_rooms();self.w.redraw()
        self.w.snap_check.setChecked(False)
        with patch('cpp_tracker.app.QInputDialog.getText',return_value=('Right',True)):
            self.w.add_zone((646,85,1200,634))
        self.assertEqual(zone_at((643,360),self.w.zones),'Outside')
        with tempfile.TemporaryDirectory() as td:
            path=str(Path(td)/'setup.json')
            with patch('cpp_tracker.app.QFileDialog.getSaveFileName',return_value=(path,'')):self.w.save_setup()
            self.w.snap_check.setChecked(True);self.w.apply_setup(path)
            self.assertFalse(self.w.snap_check.isChecked())
            self.assertFalse(self.w.canvas.snap_enabled)
            self.assertEqual(zone_at((643,360),self.w.zones),'Outside')

if __name__=='__main__':unittest.main()
