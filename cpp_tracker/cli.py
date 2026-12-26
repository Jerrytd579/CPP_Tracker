"""Headless analysis for reproducible comparisons and future batch processing."""
import argparse,json
from dataclasses import asdict
from pathlib import Path
import cv2,numpy as np
from .core import Zone,TrackingSettings,parse_time,export_results
from .video import analyze,probe

def main():
 p=argparse.ArgumentParser(description='Analyze a CPP video using a saved setup.')
 p.add_argument('video',type=Path);p.add_argument('--setup',required=True,type=Path)
 p.add_argument('--start',default=None);p.add_argument('--end',default=None);p.add_argument('--output',type=Path,required=True)
 args=p.parse_args()
 if args.output.exists():p.error('Choose a new output directory to preserve previous results.')
 data=json.loads(args.setup.read_text(encoding='utf-8'))
 info=probe(args.video)
 if data['image_size']!=[info.width,info.height]:p.error('Setup dimensions differ from the video.')
 zones=[Zone(**z) for z in data['zones']];settings=TrackingSettings(**data['tracking'])
 background=None
 if data.get('background_path'):
  bg=Path(data['background_path'])
  if not bg.is_absolute():bg=args.setup.parent/bg
  background=cv2.imdecode(np.fromfile(bg,dtype=np.uint8),cv2.IMREAD_COLOR)
 start=parse_time(args.start if args.start is not None else data.get('start','0'))
 end=parse_time(args.end if args.end is not None else data.get('end',str(info.duration)))
 rows,meta=analyze(args.video,zones,settings,start,end,background)
 meta['tracking_settings']=asdict(settings)
 export_results(args.output,rows,zones,meta)
 print(f'Saved {len(rows)} frame intervals, {sum(s.end-s.start for s in rows):.3f} seconds: {args.output.resolve()}')

if __name__=='__main__':main()
