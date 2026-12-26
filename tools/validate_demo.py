"""Compare image-based measurements against the independent animation trajectory."""
import csv,json,math,sys
from pathlib import Path
from dataclasses import asdict
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from cpp_tracker.core import Zone,TrackingSettings,visits_from_samples,export_results
from cpp_tracker.video import analyze

def main():
 demo=ROOT/'demo';setup=json.loads((demo/'demo_setup.json').read_text())
 zones=[Zone(**z) for z in setup['zones']];settings=TrackingSettings(**setup['tracking'])
 rows,meta=analyze(demo/'cpp_demo_90s.mp4',zones,settings,0,90)
 meta['tracking_settings']=asdict(settings)
 meta['source_video']='../cpp_demo_90s.mp4'
 export_results(demo/'tracker_results',rows,zones,meta)
 truth_dir=demo/'cpp_demo_90s_ground_truth'
 with (truth_dir/'visits.csv').open(encoding='utf-8-sig') as f:truth=list(csv.DictReader(f))
 visits=visits_from_samples(rows)
 assert len(visits)==len(truth)==7,'Visit count differs from independent labels'
 errors=[]
 for v,g in zip(visits,truth):
  assert v.zone==g['zone'],'Room sequence mismatch'
  errors.extend([abs(v.start-float(g['start_video_s'])),abs(v.end-float(g['end_video_s']))])
 assert max(errors)<=.25,'Boundary timing error exceeds 0.25 seconds'
 assert abs(sum(v.duration for v in visits)-90)<1e-6
 assert all(s.zone not in ('Untracked','Ambiguous') for s in rows)
 with (truth_dir/'frames.csv').open(encoding='utf-8-sig') as f:frames=list(csv.DictReader(f))
 center_errors=[math.hypot(s.x-float(g['center_x_px']),s.y-float(g['center_y_px'])) for s,g in zip(rows,frames) if s.x is not None]
 crop,crop_meta=analyze(demo/'cpp_demo_90s.mp4',zones,settings,10,70)
 assert abs(sum(s.end-s.start for s in crop)-60)<1e-6 and crop_meta['completed']
 report={'synthetic_only':True,'video':'cpp_demo_90s.mp4','duration_s':90,'frame_intervals':len(rows),
         'visits':len(visits),'tracked_percent':100,'max_boundary_error_s':max(errors),
         'mean_body_origin_error_px':float(np.mean(center_errors)),
         'p95_body_origin_error_px':float(np.percentile(center_errors,95)),
         'crop_10_to_70_total_s':sum(s.end-s.start for s in crop),
         'limitations':'Synthetic trajectory comparison, not accuracy validation on experimental footage. Rendered body origin and segmented centroid are different center definitions.'}
 (demo/'validation.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
 print(json.dumps(report,indent=2))

if __name__=='__main__':main()
