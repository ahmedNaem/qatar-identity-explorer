"""يبني مجسمات الكنوز الثمانية (low-poly) ويصدّرها GLB + معاينات PNG.
التشغيل:
  blender -b --python build_treasures.py -- <مجلد_GLB> <مجلد_المعاينات> [اسم_واحد ...]
"""
import bpy, bmesh, math, sys, os
from mathutils import Matrix, Vector

args = sys.argv[sys.argv.index('--') + 1:]
OUT_GLB, OUT_PNG = args[0], args[1]
ONLY = set(args[2:])
os.makedirs(OUT_GLB, exist_ok=True); os.makedirs(OUT_PNG, exist_ok=True)

# ───────── مواد ─────────
MATS = {}
def srgb(h):
    h = h.lstrip('#')
    return tuple((int(h[i:i + 2], 16) / 255) ** 2.2 for i in (0, 2, 4)) + (1.0,)

def mat(name, hexc, metal=0.0, rough=0.55, emit=None, double=False):
    if name in MATS: return MATS[name]
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = srgb(hexc)
    b.inputs['Metallic'].default_value = metal
    b.inputs['Roughness'].default_value = rough
    if emit:
        b.inputs['Emission Color'].default_value = srgb(emit)
        b.inputs['Emission Strength'].default_value = 1.2
    m.diffuse_color = srgb(hexc)  # لمعاينة Workbench
    m.use_backface_culling = not double
    MATS[name] = m
    return m

def palette():
    return dict(
        maroon=mat('maroon', '#8A1538', 0.0, 0.6), gold=mat('gold', '#E0A93B', 0.85, 0.3),
        copper=mat('copper', '#C77B3A', 0.8, 0.32), cream=mat('cream', '#F3E7C9', 0.0, 0.7),
        sand=mat('sand', '#D9B26F', 0.0, 0.8), brown=mat('brown', '#7A4B28', 0.0, 0.7),
        dark=mat('dark', '#2A211C', 0.0, 0.6), white=mat('white', '#F7F4EC', 0.0, 0.6),
        sea=mat('sea', '#2FA7C9', 0.0, 0.25), red=mat('red', '#B3261E', 0.0, 0.6),
        feather=mat('feather', '#8C6239', 0.0, 0.7), feather2=mat('feather2', '#5E3F22', 0.0, 0.7),
        beak=mat('beak', '#E8C766', 0.0, 0.4), eye=mat('eye', '#111111', 0.0, 0.2),
        pearl=mat('pearl', '#FFF8EE', 0.25, 0.12, emit='#FFEFD5'), shell=mat('shell', '#F1C9B8', 0.0, 0.45, double=True),
        shellin=mat('shellin', '#FBE4DA', 0.1, 0.3, double=True), spark=mat('spark', '#FFE08A', 0.0, 0.3, emit='#FFD35A'),
        green=mat('green', '#3E7D4F', 0.0, 0.7), sail=mat('sail', '#FBF7EA', 0.0, 0.8, double=True),
        sandfloor=mat('sandfloor', '#E8CF98', 0.0, 0.9), glass=mat('glass', '#BFE3EE', 0.0, 0.1, double=True),
    )

# ───────── مساعدات الشبكات ─────────
def to_obj(bm, name, mats, loc=(0, 0, 0), rot=(0, 0, 0), scale=(1, 1, 1), smooth=True, parent=None):
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    for m in mats: me.materials.append(m)
    if smooth:
        try: me.shade_smooth()
        except Exception:
            for p in me.polygons: p.use_smooth = True
    ob = bpy.data.objects.new(name, me); bpy.context.collection.objects.link(ob)
    ob.location, ob.rotation_euler, ob.scale = loc, rot, scale
    if parent: ob.parent = parent
    return ob

def sphere(name, m, r=1.0, loc=(0, 0, 0), scale=(1, 1, 1), rot=(0, 0, 0), seg=12, ring=8):
    bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=ring, radius=r)
    return to_obj(bm, name, [m], loc, rot, scale)

def cyl(name, m, r1, r2, h, loc=(0, 0, 0), rot=(0, 0, 0), seg=12, scale=(1, 1, 1), smooth=True):
    bm = bmesh.new(); bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=seg, radius1=r1, radius2=r2, depth=h)
    return to_obj(bm, name, [m], loc, rot, scale, smooth)

def box(name, m, sx, sy, sz, loc=(0, 0, 0), rot=(0, 0, 0), bevel=0.0):
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts: v.co.x *= sx; v.co.y *= sy; v.co.z *= sz
    if bevel > 0:
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel, segments=2, affine='EDGES') if False else \
            bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel, segments=2, affect='EDGES')
    return to_obj(bm, name, [m], loc, rot, smooth=bevel > 0)

def lathe(name, mats, profile, seg=16, bands=None, loc=(0, 0, 0), rot=(0, 0, 0), scale=(1, 1, 1), smooth=True, closed=False):
    """profile: [(r, z)...]. bands[i] = فهرس المادة للشريط بين النقطتين i و i+1"""
    bm = bmesh.new(); rings = []
    for (r, z) in profile:
        ring = []
        for k in range(seg):
            a = 2 * math.pi * k / seg
            ring.append(bm.verts.new((r * math.cos(a), r * math.sin(a), z)))
        rings.append(ring)
    for i in range(len(rings) - 1):
        for k in range(seg):
            k2 = (k + 1) % seg
            vs = [rings[i][k], rings[i][k2], rings[i + 1][k2], rings[i + 1][k]]
            uniq = list(dict.fromkeys(vs))
            if len(uniq) >= 3:
                try:
                    f = bm.faces.new(uniq)
                    f.material_index = bands[i] if bands else 0
                except ValueError:
                    pass
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    return to_obj(bm, name, mats, loc, rot, scale, smooth)

def sweep(name, m, pts, radii, seg=8, smooth=True):
    bm = bmesh.new(); rings = []
    P = [Vector(p) for p in pts]
    for i, p in enumerate(P):
        t = (P[min(i + 1, len(P) - 1)] - P[max(i - 1, 0)]).normalized()
        n = t.cross(Vector((0, 1, 0)))
        if n.length < 1e-4: n = t.cross(Vector((1, 0, 0)))
        n.normalize(); b = t.cross(n).normalized()
        ring = []
        for k in range(seg):
            a = 2 * math.pi * k / seg
            ring.append(bm.verts.new(p + (n * math.cos(a) + b * math.sin(a)) * radii[i]))
        rings.append(ring)
    for i in range(len(rings) - 1):
        for k in range(seg):
            k2 = (k + 1) % seg
            bm.faces.new([rings[i][k], rings[i][k2], rings[i + 1][k2], rings[i + 1][k]])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    return to_obj(bm, name, [m], smooth=smooth)

def torus(name, m, R, r, loc=(0, 0, 0), rot=(0, 0, 0), seg=20, seg2=8, scale=(1, 1, 1)):
    bm = bmesh.new(); rings = []
    for i in range(seg):
        a = 2 * math.pi * i / seg
        c = Vector((R * math.cos(a), R * math.sin(a), 0)); d = Vector((math.cos(a), math.sin(a), 0))
        ring = []
        for j in range(seg2):
            b = 2 * math.pi * j / seg2
            ring.append(bm.verts.new(c + d * (r * math.cos(b)) + Vector((0, 0, r * math.sin(b)))))
        rings.append(ring)
    for i in range(seg):
        i2 = (i + 1) % seg
        for j in range(seg2):
            j2 = (j + 1) % seg2
            bm.faces.new([rings[i][j], rings[i2][j], rings[i2][j2], rings[i][j2]])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    return to_obj(bm, name, [m], loc, rot, scale)

def tri(name, m, a, b, c):
    bm = bmesh.new(); v = [bm.verts.new(p) for p in (a, b, c)]; bm.faces.new(v)
    return to_obj(bm, name, [m], smooth=False)

def parent_all(root):
    for ob in list(bpy.context.collection.objects):
        if ob is not root and ob.parent is None: ob.parent = root

# ───────── الكنوز ─────────
def build_dallah(P, scale=1.0, loc=(0, 0, 0), tag=''):
    body = [(0.0, 0.0), (0.30, 0.0), (0.34, 0.04), (0.31, 0.16), (0.23, 0.34), (0.17, 0.52), (0.13, 0.64), (0.15, 0.68), (0.12, 0.72), (0.0, 0.72)]
    lathe('dallah_body' + tag, [P['copper']], body, seg=18, loc=loc, scale=(scale,) * 3)
    lathe('dallah_lid' + tag, [P['gold']], [(0.0, 0.72), (0.13, 0.72), (0.11, 0.78), (0.06, 0.83), (0.05, 0.9), (0.07, 0.93), (0.0, 0.97)], seg=14, loc=loc, scale=(scale,) * 3)
    torus('dallah_band' + tag, P['gold'], 0.275, 0.018, loc=(loc[0], loc[1], loc[2] + 0.27 * scale), seg=18, scale=(scale,) * 3)
    torus('dallah_band2' + tag, P['gold'], 0.19, 0.016, loc=(loc[0], loc[1], loc[2] + 0.46 * scale), seg=18, scale=(scale,) * 3)
    sp = [(0.25, 0, 0.18), (0.38, 0, 0.26), (0.5, 0, 0.4), (0.58, 0, 0.56), (0.62, 0, 0.7)]
    s = sweep('dallah_spout' + tag, P['copper'], sp, [0.07, 0.055, 0.045, 0.04, 0.05], seg=8)
    s.location = loc; s.scale = (scale,) * 3
    h = [(-0.15 - 0.3 * math.sin(math.pi * t / 10), 0, 0.38 + 0.26 * math.cos(math.pi * t / 10)) for t in range(11)]
    h = h
    hh = sweep('dallah_handle' + tag, P['dark'], h, [0.032] * 11, seg=8)
    hh.location = loc; hh.scale = (scale,) * 3

def m_dallah(P): build_dallah(P)

def m_finjan(P):
    prof = [(0.0, 0.0), (0.11, 0.0), (0.13, 0.03), (0.17, 0.14), (0.21, 0.3), (0.225, 0.42), (0.205, 0.42), (0.19, 0.38), (0.0, 0.36)]
    lathe('cup', [P['white'], P['maroon'], P['gold']], prof, seg=18, bands=[0, 0, 1, 1, 2, 0, 0, 0])
    lathe('saucer', [P['cream'], P['gold']], [(0.0, -0.03), (0.34, -0.03), (0.37, 0.0), (0.0, 0.0)], seg=22, bands=[0, 1, 0])
    for i, (x, z, r) in enumerate([(0.0, 0.62, 0.035), (0.04, 0.78, 0.03), (-0.03, 0.93, 0.025)]):
        sphere('steam%d' % i, mat('steam', '#FFFFFF', 0.0, 0.9), r=r, loc=(x, 0, z), seg=8, ring=6)

def m_falcon(P):
    cyl('perch_pole', P['brown'], 0.05, 0.06, 0.55, loc=(0, 0, 0.275))
    cyl('perch_bar', P['brown'], 0.04, 0.04, 0.62, loc=(0, 0, 0.58), rot=(0, math.pi / 2, 0), seg=8)
    cyl('perch_base', P['brown'], 0.22, 0.26, 0.05, loc=(0, 0, 0.0))
    tilt = math.radians(-22)
    sphere('body', P['feather'], 0.3, loc=(0, 0.0, 1.0), scale=(0.5, 0.62, 1.12), rot=(tilt, 0, 0))
    sphere('chest', P['cream'], 0.28, loc=(0, -0.1, 0.99), scale=(0.4, 0.44, 0.95), rot=(tilt, 0, 0))
    for i, z in enumerate((0.88, 1.0, 1.12)):
        sphere('spot%d' % i, P['feather2'], 0.035, loc=(0.0, -0.2 + 0.0 * i, z), scale=(2.2, 0.5, 0.8), seg=8, ring=6)
    sphere('head', P['feather'], 0.15, loc=(0, -0.12, 1.43), scale=(0.95, 1.1, 0.88))
    sphere('crown', P['feather2'], 0.1, loc=(0, -0.1, 1.5), scale=(1.1, 1.2, 0.5), seg=10, ring=6)
    cyl('beak', P['beak'], 0.05, 0.008, 0.14, loc=(0, -0.285, 1.385), rot=(math.radians(115), 0, 0), seg=8)
    sphere('beak_hook', P['dark'], 0.03, loc=(0, -0.335, 1.33), scale=(0.7, 1.0, 1.4), seg=8, ring=6)
    for sx in (-1, 1):
        sphere('ring%d' % sx, P['beak'], 0.04, loc=(sx * 0.11, -0.17, 1.46), seg=8, ring=6)
        sphere('eye%d' % sx, P['eye'], 0.03, loc=(sx * 0.12, -0.2, 1.46), seg=8, ring=6)
        box('tear%d' % sx, P['dark'], 0.022, 0.03, 0.1, loc=(sx * 0.115, -0.2, 1.36), rot=(0, 0, 0))
        sphere('wing%d' % sx, P['feather2'], 0.3, loc=(sx * 0.17, 0.06, 0.98), scale=(0.18, 0.5, 1.12), rot=(tilt, 0, sx * math.radians(5)))
        cyl('toe%d' % sx, P['beak'], 0.025, 0.02, 0.1, loc=(sx * 0.07, -0.03, 0.63), seg=6)
    box('tail', P['feather2'], 0.2, 0.05, 0.62, loc=(0, 0.38, 0.62), rot=(0.42, 0, 0), bevel=0.012)
    for i, y in enumerate((-0.03, 0, 0.03)):
        box('tailband%d' % i, P['cream'], 0.2, 0.052, 0.025, loc=(0, 0.33 + 0.07 * i, 0.55 - 0.08 * i), rot=(0.42, 0, 0))

def m_sadu(P):
    cols = ['maroon', 'cream', 'maroon']
    for L in range(3):
        z = 0.05 + L * 0.12
        ang = (L - 1) * 0.08
        box('layer%d' % L, P[cols[L]], 1.0, 0.7, 0.1, loc=(0.02 * L, 0, z), rot=(0, 0, ang), bevel=0.02)
        for i, (c, w) in enumerate([('gold', 0.06), ('dark', 0.1), ('white', 0.04), ('dark', 0.1), ('gold', 0.06)]):
            y = -0.22 + i * 0.11
            box('stripe%d_%d' % (L, i), P[c], 0.98, w, 0.012, loc=(0.02 * L, y, z + 0.056), rot=(0, 0, ang))
    for i in range(6):
        cyl('tassel%d' % i, P['gold'], 0.012, 0.02, 0.14, loc=(0.52, -0.3 + i * 0.12, 0.05), rot=(0, math.pi / 2, 0), seg=6)
        cyl('tassel2_%d' % i, P['dark'], 0.012, 0.02, 0.14, loc=(-0.52, -0.3 + i * 0.12, 0.05), rot=(0, math.pi / 2, 0), seg=6)

def m_majlis(P):
    box('floor', P['sandfloor'], 1.5, 1.2, 0.06, loc=(0, 0, 0), bevel=0.01)
    box('wall_back', P['cream'], 1.5, 0.07, 0.62, loc=(0, 0.565, 0.34))
    box('wall_left', P['cream'], 0.07, 1.2, 0.62, loc=(-0.715, 0, 0.34))
    box('wall_trim', P['maroon'], 1.5, 0.075, 0.07, loc=(0, 0.565, 0.6))
    box('window', P['glass'], 0.34, 0.02, 0.26, loc=(0.1, 0.52, 0.38))
    sphere('window_arch', P['glass'], 0.17, loc=(0.1, 0.52, 0.51), scale=(1, 0.12, 0.8), seg=14, ring=6)
    box('carpet', P['maroon'], 0.8, 0.6, 0.015, loc=(0.15, -0.05, 0.04))
    box('carpet_in', P['gold'], 0.68, 0.48, 0.017, loc=(0.15, -0.05, 0.042))
    box('carpet_in2', P['maroon'], 0.58, 0.38, 0.019, loc=(0.15, -0.05, 0.044))
    for i in range(4):
        box('cushB%d' % i, P['maroon' if i % 2 == 0 else 'gold'], 0.3, 0.2, 0.18, loc=(-0.5 + i * 0.34, 0.42, 0.14), bevel=0.05)
    for i in range(3):
        box('cushL%d' % i, P['gold' if i % 2 == 0 else 'maroon'], 0.2, 0.3, 0.18, loc=(-0.6, 0.15 - i * 0.34, 0.14), bevel=0.05)
    cyl('tray', P['gold'], 0.16, 0.16, 0.02, loc=(0.2, -0.05, 0.07), seg=18)
    build_dallah(P, scale=0.28, loc=(0.2, -0.05, 0.08), tag='_m')
    for i, a in enumerate((0.8, 2.2)):
        cyl('cupm%d' % i, P['white'], 0.035, 0.045, 0.06, loc=(0.2 + 0.1 * math.cos(a), -0.05 + 0.1 * math.sin(a), 0.11), seg=10)

def m_thobe(P):
    cyl('base', P['dark'], 0.4, 0.44, 0.05, loc=(0, 0, 0.025))
    cyl('pole', P['brown'], 0.03, 0.03, 0.4, loc=(0, 0, 0.25), seg=8)
    lathe('thobe', [P['white']], [(0.0, 0.08), (0.34, 0.08), (0.36, 0.12), (0.3, 0.55), (0.25, 0.9), (0.18, 1.05), (0.1, 1.1), (0.0, 1.1)], seg=16)
    for sx in (-1, 1):
        cyl('sleeve%d' % sx, P['white'], 0.1, 0.07, 0.42, loc=(sx * 0.37, 0, 0.8), rot=(0, sx * math.radians(70), 0), seg=10)
        cyl('hand%d' % sx, P['white'], 0.07, 0.07, 0.03, loc=(sx * 0.6, 0, 0.7), rot=(0, sx * math.radians(70), 0), seg=10)
    cyl('neck', P['cream'], 0.08, 0.1, 0.22, loc=(0, 0, 1.2), seg=12)
    sphere('headform', P['cream'], 0.16, loc=(0, 0, 1.38), seg=14, ring=10)
    lathe('ghutra', [P['white']], [(0.0, 1.58), (0.13, 1.56), (0.2, 1.48), (0.225, 1.38), (0.25, 1.26), (0.3, 1.16), (0.34, 1.1)], seg=18)
    torus('agal', P['dark'], 0.215, 0.024, loc=(0, 0, 1.43), seg=24)
    torus('agal2', P['dark'], 0.222, 0.022, loc=(0, 0, 1.37), seg=24)

def m_dhow(P):
    xs = [-1.0 + 2 * i / 10 for i in range(11)]
    bm = bmesh.new(); st = []
    for x in xs:
        w = max(0.015, 0.3 * math.sqrt(max(0.0, 1 - x * x ** 1.0)) * (1 - 0.35 * max(0, x)))
        rim = 0.3 + 0.3 * x * x + (0.08 if x > 0.8 else 0)
        keel = 0.04 + 0.12 * abs(x) ** 3
        pts = [(-w, rim), (-w * 0.85, rim * 0.45 + keel * 0.5), (0, keel), (w * 0.85, rim * 0.45 + keel * 0.5), (w, rim)]
        st.append([bm.verts.new((x * 1.1, p[0], p[1])) for p in pts])
    for i in range(len(st) - 1):
        for j in range(4):
            try:
                f = bm.faces.new([st[i][j], st[i][j + 1], st[i + 1][j + 1], st[i + 1][j]])
                f.material_index = 1 if j in (0, 3) else 0
            except ValueError:
                pass
    deck = [s[0] for s in st] + [s[4] for s in reversed(st)]
    try:
        f = bm.faces.new(list(dict.fromkeys(deck))); f.material_index = 2
    except ValueError:
        pass
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    to_obj(bm, 'hull', [P['brown'], P['cream'], P['sand']], loc=(0, 0, 0.12), smooth=False)
    cyl('mast', P['dark'], 0.03, 0.035, 1.5, loc=(0.1, 0, 0.9), seg=8)
    cyl('yard', P['brown'], 0.02, 0.02, 1.5, loc=(0.2, 0, 1.55), rot=(0, math.radians(-38), 0), seg=8)
    a, b, c = (0.62, 0, 1.18 + 0.12), (-0.55, 0, 0.5), (0.62, 0, 0.5)
    tri('sail', P['sail'], (-0.5, 0, 0.48), (0.62, 0, 0.48), (0.62, 0, 1.78))
    tri('sail_b', P['sail'], (-0.5, 0, 0.48), (0.62, 0, 1.78), (0.62, 0, 0.48))
    box('cabin', P['brown'], 0.34, 0.34, 0.2, loc=(-0.72, 0, 0.56), bevel=0.02)
    box('cabin_roof', P['maroon'], 0.4, 0.4, 0.04, loc=(-0.72, 0, 0.68))
    lathe('sea', [P['sea'], P['white']], [(0.0, 0.0), (1.55, 0.0), (1.62, 0.04), (1.5, 0.08), (0.0, 0.08)], seg=28, bands=[0, 1, 0, 0], scale=(1, 0.55, 1))
    for i, (x, y) in enumerate([(0.9, 0.12), (-0.2, -0.2), (-0.9, 0.18)]):
        torus('wave%d' % i, P['white'], 0.18, 0.015, loc=(x, y, 0.09), seg=16, scale=(1, 0.5, 1))

def m_pearl(P):
    def shell(name, rotx, mats):
        bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=16, v_segments=10, radius=1.0)
        for v in bm.verts: v.co.x *= 0.52; v.co.y *= 0.46; v.co.z *= 0.2
        geom = bm.verts[:] + bm.edges[:] + bm.faces[:]
        bmesh.ops.bisect_plane(bm, geom=geom, plane_co=(0, 0, 0), plane_no=(0, 0, 1), clear_inner=True, clear_outer=False)
        return to_obj(bm, name, mats, rot=(rotx, 0, 0), smooth=True)
    lo = shell('shell_low', math.pi, [P['shell']])
    lo.location = (0, 0, 0.2)
    up = shell('shell_up', math.pi, [P['shell']])
    up.location = (0, 0.4, 0.5); up.rotation_euler = (math.radians(-62), 0, 0)
    sphere('inner_low', P['shellin'], 0.5, loc=(0, 0, 0.215), scale=(0.95, 0.88, 0.1), seg=16, ring=6)
    sphere('pearl', P['pearl'], 0.24, loc=(0, -0.02, 0.4), seg=20, ring=14)
    for i, (x, y, z, s) in enumerate([(0.38, -0.2, 0.62, 0.05), (-0.4, -0.15, 0.7, 0.04), (0.1, -0.35, 0.85, 0.045), (-0.2, 0.0, 0.95, 0.035)]):
        bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0)
        to_obj(bm, 'spark%d' % i, [P['spark']], loc=(x, y, z), rot=(0.6, 0.6, 0.0), scale=(s, s, s * 2.2), smooth=False)

MODELS = dict(dallah=m_dallah, finjan=m_finjan, falcon=m_falcon, sadu=m_sadu, majlis=m_majlis, thobe=m_thobe, dhow=m_dhow, pearl=m_pearl)

# ───────── تشغيل ─────────
def bounds():
    mn = Vector((1e9,) * 3); mx = Vector((-1e9,) * 3)
    for ob in bpy.context.collection.objects:
        if ob.type != 'MESH': continue
        for c in ob.bound_box:
            w = ob.matrix_world @ Vector(c)
            mn = Vector(map(min, mn, w)); mx = Vector(map(max, mx, w))
    return mn, mx

def render_preview(name):
    sc = bpy.context.scene
    sc.render.engine = 'BLENDER_WORKBENCH'
    sh = sc.display.shading; sh.light = 'STUDIO'; sh.color_type = 'MATERIAL'; sh.show_cavity = False
    sc.render.resolution_x = sc.render.resolution_y = 480
    sc.render.film_transparent = False
    sc.world = bpy.data.worlds.new('w'); sc.world.color = (0.93, 0.88, 0.8)
    mn, mx = bounds(); c = (mn + mx) / 2; s = max((mx - mn).length, 0.5)
    cam = bpy.data.objects.new('cam', bpy.data.cameras.new('cam')); bpy.context.collection.objects.link(cam)
    cam.location = c + Vector((0.8, -1.5, 0.75)) * s * 0.95
    d = (c - cam.location).normalized()
    cam.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
    cam.data.lens = 50
    sc.camera = cam
    sc.render.filepath = os.path.join(OUT_PNG, name + '.png')
    bpy.ops.render.render(write_still=True)

def export(name):
    for ob in bpy.context.collection.objects: ob.select_set(True)
    bpy.ops.export_scene.gltf(filepath=os.path.join(OUT_GLB, name + '.glb'), export_format='GLB', use_selection=True,
                              export_apply=True, export_yup=True)

for name, fn in MODELS.items():
    if ONLY and name not in ONLY: continue
    bpy.ops.wm.read_factory_settings(use_empty=True); MATS.clear()
    P = palette(); fn(P)
    export(name)
    render_preview(name)
    print('BUILT', name)
