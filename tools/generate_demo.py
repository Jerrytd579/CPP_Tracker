"""Render an original, deterministic synthetic CPP video and independent trajectory labels.
Uses included 3-D rat sprites (made by render_rat.py), not footage of a real animal.
python tools/generate_demo.py --seconds 90
python tools/generate_demo.py --seconds 1500 --output demo/cpp_demo_25min.mp4
The 90-second behavioral trajectory repeats for longer files; labels are regenerated.
"""
from __future__ import annotations
import argparse, csv, json, math, sys
from pathlib import Path
from fractions import Fraction
import av,cv2,numpy as np
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from cpp_tracker.core import Zone,Sample,visits_from_samples,export_results

W,H,FPS=1280,720,24
KNOTS=np.array([
 [0,320,270],[4,270,420],[8,440,450],[12,430,360],[14,640,360],[16,850,360],
 [19,850,360],[22,1000,270],[27,1000,450],[31,830,400],[34,640,360],[36,430,360],
 [39,430,360],[43,280,270],[47,380,460],[50,640,360],[52,880,360],[56,980,450],
 [60,860,270],[63,640,360],[65,420,360],[70,260,460],[73,430,360],[75,640,360],
 [77,900,360],[81,990,270],[84,640,360],[86,430,360],[90,320,270]],float)


SLOPES=np.diff(KNOTS[:,1:],axis=0)/np.diff(KNOTS[:,0])[:,None]
TANGENTS=np.zeros_like(KNOTS[:,1:])
for j in range(1,len(KNOTS)-1):
 for k in range(2):
  a,b=SLOPES[j-1,k],SLOPES[j,k]
  if a*b>0:TANGENTS[j,k]=2*a*b/(a+b)


def trajectory(t):
 t=t%90
 i=max(0,min(len(KNOTS)-2,np.searchsorted(KNOTS[:,0],t,side='right')-1))
 a,b=KNOTS[i],KNOTS[i+1];dt=b[0]-a[0];u=(t-a[0])/dt
 m0,m1=TANGENTS[i]*dt,TANGENTS[i+1]*dt
 p=(2*u**3-3*u*u+1)*a[1:]+(u**3-2*u*u+u)*m0+(-2*u**3+3*u*u)*b[1:]+(u**3-u*u)*m1
 v=((6*u*u-6*u)*a[1:]+(3*u*u-4*u+1)*m0+(-6*u*u+6*u)*b[1:]+(3*u*u-2*u)*m1)/dt
 speed=float(np.linalg.norm(v))
 if speed<.01:
  v=b[1:]-a[1:]
  if np.linalg.norm(v)<.01:v=a[1:]-KNOTS[max(0,i-1),1:]
 angle=math.degrees(math.atan2(-v[1],v[0]))
 return p,angle,speed


def arena():
 rng=np.random.default_rng(83)
 image=np.zeros((H,W,3),np.uint8)
 yy,xx=np.mgrid[:H,:W]
 grain=rng.normal(0,.9,(H,W))
 for c,base in enumerate([113,116,113]):image[:,:,c]=np.clip(base+grain+2*np.sin(xx/120),0,255)
 # Outer frame, shadow, floor and a small central doorway.
 cv2.rectangle(image,(59,58),(1225,668),(53,56,57),-1)
 cv2.rectangle(image,(57,52),(1218,657),(183,185,180),-1)
 cv2.rectangle(image,(71,70),(1209,645),(45,48,47),-1)
 noise=rng.normal(0,.85,(556,1120))
 for c in range(3):
  floor=74+noise+(np.arange(1120)[None,:]>=560)*17+1.2*np.sin(np.arange(556)[:,None]/55)
  image[82:638,80:1200,c]=np.clip(floor+(1 if c==1 else 0),0,255)
 # Very fine worn floor marks, held fixed throughout the clip.
 for _ in range(110):
  x=int(rng.integers(95,1185));y=int(rng.integers(95,625))
  val=90 if x<640 else 106
  cv2.line(image,(x,y),(x+int(rng.integers(-18,19)),y+int(rng.integers(-2,3))),(val,val,val),1,cv2.LINE_AA)
 # Stripe pattern appears only on room walls, outside the tracking rectangles.
 for x in range(76,638,32):
  color=(216,215,209) if (x//32)%2==0 else (28,30,29)
  cv2.rectangle(image,(x,59),(x+30,80),color,-1)
  cv2.rectangle(image,(x,640),(x+30,653),color,-1)
 for y in range(82,638,32):
  color=(211,211,206) if (y//32)%2==0 else (31,33,32)
  cv2.rectangle(image,(60,y),(77,y+30),color,-1)
 for ya,yb in [(80,270),(450,640)]:
  cv2.rectangle(image,(627,ya),(654,yb),(41,43,43),-1)
  cv2.rectangle(image,(635,ya),(647,yb),(122,123,119),-1)
  cv2.line(image,(635,ya),(635,yb),(172,173,166),2)
 # Shallow shadows at the inner walls.
 shadow=np.zeros((H,W),np.float32)
 cv2.rectangle(shadow,(80,82),(1200,638),.12,6)
 shadow=cv2.GaussianBlur(shadow,(21,21),4)
 image=np.clip(image.astype(float)*(1-shadow[:,:,None]),0,255).astype(np.uint8)
 for x in (66,1210):
  for y in (62,648):
   cv2.circle(image,(x,y),4,(75,76,73),-1,cv2.LINE_AA);cv2.line(image,(x-2,y),(x+2,y),(150,152,147),1)
 cv2.putText(image,'SYNTHETIC CPP TEST  |  NOT EXPERIMENTAL FOOTAGE',(82,31),cv2.FONT_HERSHEY_SIMPLEX,.52,(231,233,229),1,cv2.LINE_AA)
 cv2.putText(image,'STRIPED',(84,691),cv2.FONT_HERSHEY_SIMPLEX,.48,(228,231,225),1,cv2.LINE_AA)
 cv2.putText(image,'GRAY',(1115,691),cv2.FONT_HERSHEY_SIMPLEX,.48,(228,231,225),1,cv2.LINE_AA)
 return image


def composite(base,sprite,position,angle):
 # Sprite projection: 480 px spans 3.3 world units, body origin at its center.
 size=366
 sprite=cv2.resize(sprite,(size,size),interpolation=cv2.INTER_AREA)
 M=cv2.getRotationMatrix2D((size/2,size/2),angle,1)
 sprite=cv2.warpAffine(sprite,M,(size,size),flags=cv2.INTER_LINEAR,borderMode=cv2.BORDER_CONSTANT)
 x=int(round(position[0]-size/2));y=int(round(position[1]-size/2))
 x0,y0=max(0,x),max(0,y);x1,y1=min(W,x+size),min(H,y+size)
 crop=sprite[y0-y:y1-y,x0-x:x1-x]
 alpha=crop[:,:,3:4].astype(np.float32)/255
 output=base.copy()
 # Contact shadow follows the body and tail, softened to match diffuse lab light.
 shadow=cv2.GaussianBlur(sprite[:,:,3],(21,21),4).astype(np.float32)/255*.24
 sh=shadow[y0-y:y1-y,x0-x:x1-x,None]
 roi=output[y0:y1,x0:x1].astype(np.float32)*(1-sh)
 output[y0:y1,x0:x1]=(roi*(1-alpha)+crop[:,:,:3]*alpha).astype(np.uint8)
 return output


def main():
 p=argparse.ArgumentParser();p.add_argument('--seconds',type=float,default=90);p.add_argument('--output',type=Path,default=ROOT/'demo'/'cpp_demo_90s.mp4')
 args=p.parse_args()
 if not 0<args.seconds<=86400:raise SystemExit('Duration must be 0–86400 seconds.')
 output=args.output.resolve();output.parent.mkdir(parents=True,exist_ok=True)
 sprites=[cv2.imread(str(ROOT/'demo'/'assets'/f'rat_{i:02d}.png'),cv2.IMREAD_UNCHANGED) for i in range(8)]
 if any(s is None for s in sprites):raise SystemExit('Rat assets missing. Run tools/render_rat.py with Blender first.')
 background=arena();cv2.imwrite(str(output.parent/'empty_arena.png'),background)
 zones=[Zone('Striped',80,82,640,638),Zone('Gray',640,82,1200,638)]
 settings={'mode':'light','threshold':155,'min_area':600,'max_area':20000,'opening':9,'ambiguity_ratio':.7,'max_gap_s':.5}
 setup={'version':1,'image_size':[W,H],'zones':[asdict_zone(z) for z in zones],'tracking':settings,'background_path':None,'start':'00:00','end':str(args.seconds),'live_duration':'20:00'}
 (output.parent/'demo_setup.json').write_text(json.dumps(setup,indent=2),encoding='utf-8')
 samples=[];count=round(args.seconds*FPS)
 with av.open(str(output),'w') as out:
  stream=out.add_stream('libx264',rate=FPS);stream.width=W;stream.height=H;stream.pix_fmt='yuv420p';stream.options={'crf':'21','preset':'fast'}
  for i in range(count):
   t=i/FPS;position,angle,speed=trajectory(t)
   phase=int(t*(9 if speed>5 else 1.5))%8
   frame=composite(background,sprites[phase],position,angle)
   cv2.putText(frame,f'{int(t//60):02d}:{t%60:06.3f}  /  {args.seconds:.0f} s',(500,691),cv2.FONT_HERSHEY_SIMPLEX,.48,(228,231,225),1,cv2.LINE_AA)
   vf=av.VideoFrame.from_ndarray(frame,format='bgr24');vf.pts=i;vf.time_base=Fraction(1,FPS)
   for packet in stream.encode(vf):out.mux(packet)
   label='Striped' if position[0]<640 else 'Gray'
   samples.append(Sample(t,(i+1)/FPS,float(position[0]),float(position[1]),label,0,'Independent animation body-origin trajectory'))
   if i==0:cv2.imwrite(str(output.parent/'demo_preview.png'),frame)
   if i and i%(FPS*15)==0:print(f'Rendered {i/FPS:.0f}/{args.seconds:.0f} seconds',flush=True)
  for packet in stream.encode():out.mux(packet)
 export_results(output.parent/(output.stem+'_ground_truth'),samples,zones,{'source_video':str(output),'synthetic':True,'label_definition':'Projected body origin from animation, independent of image segmentation; includes up to one-frame quantization','expected_duration':count/FPS})
 print('Created',output,flush=True)


def asdict_zone(z):
 return {'name':z.name,'x1':z.x1,'y1':z.y1,'x2':z.x2,'y2':z.y2}

if __name__=='__main__':main()
