import unittest
import cv2
import numpy as np
from cpp_tracker.calibration import measure_intensity,suggest_threshold,snap_rectangle
from cpp_tracker.core import Zone,zone_at,Sample,visits_from_samples,validate_zones

class CalibrationTests(unittest.TestCase):
    def test_patch_statistics_use_grayscale_pixels(self):
        image=np.zeros((6,8,3),np.uint8)
        image[1:3,2:4]=[[[10,10,10],[30,30,30]],[[50,50,50],[70,70,70]]]
        result=measure_intensity(image,(2,1,4,3))
        self.assertEqual(result.pixels,4)
        self.assertEqual(result.mean,40);self.assertEqual(result.median,40)
        self.assertEqual((result.minimum,result.maximum),(10,70))
        image[:]=[255,0,0]
        self.assertEqual(measure_intensity(image,(0,0,1,1)).median,int(cv2.cvtColor(image,cv2.COLOR_BGR2GRAY)[0,0]))

    def test_single_pixel_and_reversed_drag_at_edges(self):
        image=np.full((10,20,3),170,np.uint8)
        result=measure_intensity(image,(20,10,20,10))
        self.assertEqual(result.pixels,1);self.assertEqual(result.median,170)
        self.assertEqual(measure_intensity(image,(8,7,2,3)).pixels,24)

    def test_difference_mode_matches_detector_even_for_darker_rat(self):
        bg=np.full((10,20,3),150,np.uint8);image=bg.copy();image[2:5,2:5]=50
        rat=measure_intensity(image,(2,2,5,5),'background',bg)
        floor=measure_intensity(image,(10,2,15,5),'background',bg)
        self.assertEqual(rat.median,100);self.assertEqual(rat.raw_median,50)
        self.assertEqual(suggest_threshold(rat,floor,'background'),(50,False))
        with self.assertRaises(ValueError):measure_intensity(image,(2,2,5,5),'background')

    def test_suggestion_handles_light_dark_and_wrong_direction(self):
        image=np.zeros((10,20,3),np.uint8);image[:,:10]=60;image[:,10:]=180
        low=measure_intensity(image,(0,0,10,10),'light');high=measure_intensity(image,(10,0,20,10),'light')
        self.assertEqual(suggest_threshold(high,low,'light'),(120,False))
        with self.assertRaises(ValueError):suggest_threshold(low,high,'light')
        dark=measure_intensity(image,(0,0,10,10),'dark');floor=measure_intensity(image,(10,0,20,10),'dark')
        self.assertEqual(suggest_threshold(dark,floor,'dark'),(120,False))

    def test_overlap_is_reported_instead_of_claiming_a_clean_separation(self):
        image=np.zeros((10,20,3),np.uint8)
        image[:,:10]=np.arange(10,dtype=np.uint8)[None,:,None]*10+80
        image[:,10:]=np.arange(10,dtype=np.uint8)[None,:,None]*10+100
        rat=measure_intensity(image,(10,0,20,10));floor=measure_intensity(image,(0,0,10,10))
        cutoff,overlap=suggest_threshold(rat,floor,'light')
        self.assertTrue(overlap);self.assertEqual(cutoff,135)

    def test_snap_eliminates_gap_without_suppressing_outside_or_time(self):
        left=Zone('Left',0,0,100,100);right=Zone('Right',104,2,200,98)
        old=[left,right]
        xy=[(50,50),(102,50),(150,50)];times=[0,1,1.4,2]
        before=[Sample(times[i],times[i+1],*xy[i],zone_at(xy[i],old)) for i in range(3)]
        self.assertAlmostEqual(sum(v.duration for v in visits_from_samples(before) if v.zone=='Outside'),.4)
        coords,guides=snap_rectangle((right.x1,right.y1,right.x2,right.y2),[left],6)
        updated=[left,Zone('Right',*coords)];validate_zones(updated,220,110)
        after=[Sample(times[i],times[i+1],*xy[i],zone_at(xy[i],updated)) for i in range(3)]
        self.assertEqual([v.zone for v in visits_from_samples(after)],['Left','Right'])
        self.assertAlmostEqual(sum(v.duration for v in visits_from_samples(after)),2)
        self.assertEqual(zone_at((100,50),updated),'Right')
        self.assertEqual(zone_at((210,50),updated),'Outside')
        self.assertEqual(zone_at(None,updated),'Untracked')
        self.assertEqual((right.x1,right.y1,right.y2),(104,2,98))

    def test_stacked_rooms_and_intentional_distant_gap(self):
        top=Zone('Top',0,0,100,50)
        coords,_=snap_rectangle((2,54,98,100),[top],6)
        self.assertEqual(coords,(0,50,100,100))
        distant=(0,70,100,100)
        self.assertEqual(snap_rectangle(distant,[top],6)[0],distant)
        distant_offset=(3,70,98,100)
        self.assertEqual(snap_rectangle(distant_offset,[top],6),(distant_offset,[]))
        self.assertEqual(snap_rectangle((2,54,98,100),[top],0)[0],(2,54,98,100))

if __name__=='__main__':unittest.main()
