# blender -b -P s1b_fix_back_janus.py -- <in.glb> <out_dir> [back_squash=0.25]
# Stage 1 (0 Tripo credits): normalize Tripo GLB (face -Y, bottom z=0, height 1.0),
# erase the second face on the back of the head (weighted Laplacian smoothing + soft clamp),
# thin the torso back by back_squash, recalc normals, save prep_fixed.blend + .glb, print PASS/FAIL.
import bpy, sys, os, math, bmesh
from mathutils import Vector
a = sys.argv[sys.argv.index("--")+1:]
glb, out = a[0], a[1]; squash = float(a[2]) if len(a) > 2 else 0.25
os.makedirs(out, exist_ok=True)

def sstep(e0, e1, x):
    t = max(0.0, min(1.0, (x - e0) / (e1 - e0))); return t*t*(3 - 2*t)

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=glb)
ms = [o for o in bpy.context.scene.objects if o.type == "MESH"]
bpy.ops.object.select_all(action="DESELECT")
for o in ms: o.select_set(True)
bpy.context.view_layer.objects.active = ms[0]
if len(ms) > 1: bpy.ops.object.join()
ob = bpy.context.view_layer.objects.active
bpy.ops.object.parent_clear(type="CLEAR_KEEP_TRANSFORM")
for o in list(bpy.context.scene.objects):
    if o.type != "MESH": bpy.data.objects.remove(o)
ob.name = "MonaMesh"
bpy.ops.object.select_all(action="DESELECT"); ob.select_set(True)
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
me = ob.data
vs = [v.co for v in me.vertices]
mn = Vector((min(v.x for v in vs), min(v.y for v in vs), min(v.z for v in vs)))
mx = Vector((max(v.x for v in vs), max(v.y for v in vs), max(v.z for v in vs)))
s = 1.0 / (mx.z - mn.z); off = Vector(((mn.x+mx.x)/2, (mn.y+mx.y)/2, mn.z))
for v in me.vertices: v.co = (v.co - off) * s

def head_back_stats(m):
    band = [v.co for v in m.vertices if 0.76 < v.co.z < 0.92 and abs(v.co.x) < 0.10 and v.co.y > 0.02]
    if not band: return 0, 0
    ys = [c.y for c in band]
    # bumpiness: std of y among back-head verts in thin x columns (face features = high local variance)
    cols = {}
    for c in band: cols.setdefault((int(c.x*40), int(c.z*40)), []).append(c.y)
    rough = 0.0; n = 0
    for k, col in cols.items():
        nb = [cols.get((k[0]+dx, k[1]+dz)) for dx, dz in ((1,0),(-1,0),(0,1),(0,-1))]
        nb = [max(x) for x in nb if x]
        if nb: rough += abs(max(col) - sum(nb)/len(nb)); n += 1
    return max(ys), rough / max(n, 1)

y0, r0 = head_back_stats(me)
bm = bmesh.new(); bm.from_mesh(me)
# Tripo GLB is split at every UV seam -> weld (UVs live on loops, so they survive)
nv0 = len(bm.verts)
bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
print("FIX welded verts: %d -> %d" % (nv0, len(bm.verts)))
bm.verts.ensure_lookup_table()

# --- 1) back of head: weighted Laplacian smoothing (kills nose/eyes, keeps skull shape)
w = {}
for v in bm.verts:
    c = v.co
    if c.z > 0.70 and abs(c.x) < 0.14 and c.y > 0.0:
        wt = sstep(0.70, 0.76, c.z) * sstep(0.00, 0.05, c.y) * (1 - sstep(0.11, 0.14, abs(c.x)))
        if wt > 0: w[v.index] = wt
# pull back-head toward a smooth skull ellipsoid (center/radii measured from cross-sections)
EC = Vector((0.0, 0.0, 0.845)); ER = Vector((0.118, 0.125, 0.165))
for i, wt in w.items():
    c = bm.verts[i].co; d = c - EC
    k = math.sqrt((d.x/ER.x)**2 + (d.y/ER.y)**2 + (d.z/ER.z)**2)
    if k > 1e-6:
        tgt = EC + d / k
        c[:] = c.lerp(tgt, 0.85 * wt)
for it in range(40):
    new = {}
    for i, wt in w.items():
        v = bm.verts[i]; nb = [e.other_vert(v).co for e in v.link_edges]
        if not nb: continue
        avg = sum(nb, Vector()) / len(nb)
        new[i] = v.co.lerp(avg, 0.6 * wt)
    for i, c in new.items(): bm.verts[i].co = c
# soft clamp: compress what still sticks out behind y=0.11
YL = 0.11
for i, wt in w.items():
    c = bm.verts[i].co
    if c.y > YL:
        c.y = YL + (c.y - YL) * (1 - 0.6 * wt)

# --- 2) torso back: squash depth behind y=0.04 for z<0.68 (fades out toward neck)
SQ0 = 0.04
nsq = 0
for v in bm.verts:
    c = v.co
    if c.z < 0.70 and c.y > SQ0:
        f = (1 - sstep(0.62, 0.70, c.z)) * sstep(SQ0, SQ0 + 0.03, c.y)
        if f > 0:
            c.y = SQ0 + (c.y - SQ0) * (1 - squash * f); nsq += 1

bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
nonman = sum(1 for e in bm.edges if not e.is_manifold)
bound = sum(1 for e in bm.edges if e.is_boundary)
bm.to_mesh(me); bm.free(); me.update()
for p in me.polygons: p.use_smooth = True
y1, r1 = head_back_stats(me)
vs = [v.co for v in me.vertices]
depth_torso = max(c.y for c in vs if c.z < 0.65) - min(c.y for c in vs if c.z < 0.65)
print("FIX head-back verts smoothed:", len(w), " torso verts squashed:", nsq)
print("FIX head back max y: %.3f -> %.3f   back roughness: %.4f -> %.4f" % (y0, y1, r0, r1))
print("FIX torso depth (z<0.65): %.3f   non-manifold edges: %d (boundary %d)" % (depth_torso, nonman, bound))
print("FIX faces", len(me.polygons), "verts", len(me.vertices))
ok = r1 < r0 * 0.6 and y1 <= 0.125
print(("PASS" if ok else "FAIL") + ": back-head features flattened (roughness -%.0f%%)" % (100*(1 - r1/max(r0,1e-9))))
print(("PASS" if nonman - bound == 0 else "WARN") + ": non-manifold (excluding open borders) = %d" % (nonman - bound))
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out, "prep_fixed.blend"))
bpy.ops.export_scene.gltf(filepath=os.path.join(out, "prep_fixed.glb"), use_selection=False)
print("FIX saved", out)
