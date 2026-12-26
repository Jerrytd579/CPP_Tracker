"""Optional asset generator: blender -b -t 4 --python tools/render_rat.py.
Creates original synthetic rat sprites for the reproducible video generator.
"""
import bpy, math, os, random
from mathutils import Vector
from pathlib import Path
root=Path(__file__).resolve().parents[1]/'demo'/'assets'
root.mkdir(parents=True,exist_ok=True)
bpy.ops.object.select_all(action='SELECT')
bpy.ops.object.delete(use_global=False)
scene=bpy.context.scene
scene.render.engine='CYCLES'
scene.cycles.samples=24
scene.cycles.use_denoising=False
scene.render.resolution_x=480
scene.render.resolution_y=480
scene.render.resolution_percentage=100
scene.render.film_transparent=True
scene.render.image_settings.file_format='PNG'
scene.render.image_settings.color_mode='RGBA'
scene.world.color=(.5,.5,.5)
scene.view_settings.view_transform='AgX'

def material(name,color,rough=.5):
 m=bpy.data.materials.new(name);m.diffuse_color=(*color,1);m.use_nodes=True
 bs=m.node_tree.nodes.get('Principled BSDF');bs.inputs['Base Color'].default_value=(*color,1);bs.inputs['Roughness'].default_value=rough
 return m
white=material('Warm ivory fur',(.82,.80,.72),.82)
skin=material('Translucent pink skin',(.64,.32,.30),.6)
skin.node_tree.nodes.get('Principled BSDF').inputs['Subsurface Weight'].default_value=.12
eye=material('Dark ruby eyes',(.055,.008,.009),.16)
whisker=material('Fine whiskers',(.72,.70,.65),.6)
fur=material('Fur strands',(.86,.84,.77),.9)

# Continuous torso with natural taper, rather than a set of visible spheres.
verts=[];faces=[]
rings=[(-.62,.025,.04,.20),(-.55,.19,.20,.25),(-.4,.27,.27,.29),(-.15,.29,.29,.30),(.12,.24,.25,.30),(.32,.18,.20,.28),(.48,.145,.15,.25),(.65,.11,.1,.22),(.79,.035,.035,.19)]
for x,ry,rz,zc in rings:
 for j in range(40):
  t=2*math.pi*j/40;verts.append((x,ry*math.cos(t),zc+rz*math.sin(t)))
for i in range(len(rings)-1):
 for j in range(40):
  faces.append((i*40+j,i*40+(j+1)%40,(i+1)*40+(j+1)%40,(i+1)*40+j))
faces.append(tuple(reversed(range(40))));faces.append(tuple((len(rings)-1)*40+j for j in range(40)))
mesh=bpy.data.meshes.new('Rat body mesh');mesh.from_pydata(verts,[],faces);mesh.update()
body=bpy.data.objects.new('Rat body',mesh);bpy.context.collection.objects.link(body);body.data.materials.append(white)
for p in mesh.polygons:p.use_smooth=True
sub=body.modifiers.new('Natural smooth surface','SUBSURF');sub.levels=2;sub.render_levels=2
bpy.context.view_layer.objects.active=body;body.select_set(True)
bpy.ops.object.particle_system_add()
ps=body.particle_systems[-1].settings;ps.type='HAIR';ps.count=7000;ps.hair_length=.018;ps.hair_step=2
ps.child_type='INTERPOLATED';ps.child_percent=3;ps.rendered_child_count=5
ps.root_radius=.0012;ps.tip_radius=.00025;ps.radius_scale=1;ps.roughness_1=.006
body.data.materials.append(fur);ps.material=2
body.select_set(False)

def sphere(name,loc,scale,mat):
 bpy.ops.mesh.primitive_uv_sphere_add(segments=32,ring_count=20,location=loc)
 o=bpy.context.object;o.name=name;o.scale=scale;o.data.materials.append(mat)
 for p in o.data.polygons:p.use_smooth=True
 return o

for side in (-1,1):
 ear=sphere('Round thin ear',(.43,side*.14,.39),(.105,.065,.025),skin)
 ear.rotation_euler.x=side*.55
 sphere('Eye',(.61,side*.094,.282),(.023,.016,.023),eye)
sphere('Nose',(.791,0,.196),(.022,.038,.025),skin)
paws=[]
for x,y in [(-.35,-.23),(-.35,.23),(.27,-.175),(.27,.175)]:
 p=sphere('Paw',(x,y,.055),(.09,.045,.03),skin);paws.append((p,p.location.copy()))
 for i in range(4):
  sphere('Toe',(x+.06,y+(i-1.5)*.018,.045),(.04,.009,.012),skin)

def curve(name,points,radius,mat):
 c=bpy.data.curves.new(name,'CURVE');c.dimensions='3D';c.resolution_u=12;c.bevel_depth=radius;c.bevel_resolution=2
 s=c.splines.new('BEZIER');s.bezier_points.add(len(points)-1)
 for p,co in zip(s.bezier_points,points):p.co=co;p.handle_left_type='AUTO';p.handle_right_type='AUTO'
 o=bpy.data.objects.new(name,c);bpy.context.collection.objects.link(o);o.data.materials.append(mat);return o
for side in (-1,1):
 for k in range(6):
  curve('Whisker',[(.72,side*.04,.21),(.75-k*.025,side*.15,.22),(.87-k*.065,side*.29,.23)],.0012,whisker)
# Tail tapers along its length and flexes between gait phases.
tail=curve('Tapered tail',[(-.57,0,.14),(-.8,.01,.06),(-1.04,.12,.035),(-1.27,.2,.03),(-1.49,.18,.03)],.038,skin)
for p,r in zip(tail.data.splines[0].bezier_points,[1,.78,.5,.28,.025]):p.radius=r
# Camera exactly overhead, with +X toward the right of each sprite.
bpy.ops.object.camera_add(location=(0,0,7));camera=bpy.context.object;camera.rotation_euler=(0,0,0)
camera.rotation_euler=(Vector((0,0,0))-camera.location).to_track_quat('-Z','Y').to_euler();camera.data.type='ORTHO';camera.data.ortho_scale=3.3;scene.camera=camera
bpy.ops.object.light_add(type='AREA',location=(-2,-1,5));bpy.context.object.data.energy=350;bpy.context.object.data.shape='DISK';bpy.context.object.data.size=4
bpy.ops.object.light_add(type='AREA',location=(2,2,4));bpy.context.object.data.energy=100;bpy.context.object.data.size=3
for phase in range(8):
 angle=phase*math.tau/8
 body.scale.y=1+.018*math.sin(angle)
 for i,(p,base) in enumerate(paws):p.location.x=base.x+.06*math.sin(angle+(i%2)*math.pi)
 for i,p in enumerate(tail.data.splines[0].bezier_points):p.co.y=[0,.01,.12,.2,.18][i]+(i/4)*.07*math.sin(angle+i*.45)
 scene.render.filepath=str(root/f'rat_{phase:02d}.png')
 bpy.ops.render.render(write_still=True)
print('Created rat sprites in',root)
