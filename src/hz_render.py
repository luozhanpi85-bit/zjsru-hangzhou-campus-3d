# -*- coding: utf-8 -*-
"""CPU painter renderer for the campus model (no GPU / textures / external assets).

Renders five presentation views from the same parametric scene used for GLB/CAD.
This is a clean, illustrative architectural visualization rather than a photoreal
or survey image.
"""
from __future__ import annotations
import argparse
import math
import sys
import time
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageFilter
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hz_build
from hz_scene import hex_rgb, vdot, vsub, vadd, vmul, vnorm, convex_hull

ROOT = Path(__file__).resolve().parents[1]
VIEWS = ROOT / "views"
PREVIEW = ROOT / "research" / "previews"
LIGHT = vnorm((-0.46, -0.62, 0.78))
FONT_REG = r"C:\Windows\Fonts\msyh.ttc"
FONT_BOLD = r"C:\Windows\Fonts\msyhbd.ttc"


class Camera:
    def __init__(self, eye, target, fov_y_deg=35.0, width=2000, height=1250, ss=2):
        self.eye = tuple(float(v) for v in eye)
        self.target = tuple(float(v) for v in target)
        self.fov_y = math.radians(fov_y_deg)
        self.width, self.height, self.ss = width, height, ss
        self.W, self.H = width*ss, height*ss
        self.forward = vnorm(vsub(self.target, self.eye))
        world_up = (0.0, 0.0, 1.0)
        self.right = vnorm(_cross(self.forward, world_up))
        self.up = _cross(self.right, self.forward)
        self.focal = (self.H / 2.0) / math.tan(self.fov_y / 2.0)
        self.cx, self.cy = self.W/2.0, self.H/2.0

    def to_cam(self, p):
        v = vsub(p, self.eye)
        return (vdot(v, self.right), vdot(v, self.up), vdot(v, self.forward))

    def project_cam(self, c):
        xc, yc, zc = c
        if zc <= 0.15:
            return None
        return (self.cx + self.focal*xc/zc, self.cy - self.focal*yc/zc, zc)

    def project(self, p):
        return self.project_cam(self.to_cam(p))


def _cross(a, b):
    return (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])


def color_rgb(hexstr):
    return tuple(int(round(c*255)) for c in hex_rgb(hexstr))


def shade_color(base_rgb, shade, tint=None):
    out = []
    for i, c in enumerate(base_rgb):
        v = c * shade
        if tint:
            v += tint[i]*4.5
        out.append(int(max(0, min(255, round(v)))))
    return tuple(out)


def auto_frame(direction, target, fov, width, height, points, margin=0.055):
    """Binary-search camera distance along direction so projected points fit."""
    d = vnorm(direction)
    aspect = width/height
    lo, hi = 60.0, 5000.0
    for _ in range(45):
        r = (lo+hi)/2
        eye = vadd(target, vmul(d, r))
        cam = Camera(eye, target, fov, width, height, ss=1)
        ok = True
        for p in points:
            q = cam.project(p)
            if q is None:
                ok = False; break
            nx = (q[0]/width - 0.5)*2
            ny = (q[1]/height - 0.5)*2
            if abs(nx) > 1-margin or abs(ny) > 1-margin:
                ok = False; break
        if ok:
            hi = r
        else:
            lo = r
    return vadd(target, vmul(d, hi)), hi


def draw_ground_pass(img, S, cam, shadows_from=None):
    """Draw all flat ground surfaces/shadows onto the supersampled RGB image."""
    dr = ImageDraw.Draw(img)
    scale = cam.ss

    def project_ground(vertices, near=0.25):
        """Sutherland-Hodgman clip in camera space, then perspective project."""
        cs = [cam.to_cam(p) for p in vertices]
        out = []
        n = len(cs)
        for i in range(n):
            a = cs[i]; b = cs[(i+1) % n]
            ain = a[2] >= near; bin_ = b[2] >= near
            if ain:
                out.append(a)
            if ain != bin_:
                t = (near - a[2]) / (b[2] - a[2])
                out.append((a[0]+(b[0]-a[0])*t, a[1]+(b[1]-a[1])*t, near))
        pts = []
        for c in out:
            q = cam.project_cam(c)
            if q is None:
                return []
            pts.append((q[0], q[1]))
        return pts
    # ground overlays ordered by semantic layer
    for gp in sorted(S.ground, key=lambda g: g["order"]):
        pts = project_ground(gp["pts"])
        if len(pts) < 2:
            continue
        def resolve(c):
            return color_rgb(S.materials[c] if c in S.materials else c)
        base = resolve(gp["mat"])
        if gp.get("outline_only"):
            col = resolve(gp.get("outline") or gp["mat"])
            w = max(1, int(round((gp["outline_width"] or 1)*scale)))
            if len(pts) >= 3:
                dr.line(pts + [pts[0]], fill=col, width=w, joint="curve")
            else:
                dr.line(pts, fill=col, width=w)
        else:
            dr.polygon(pts, fill=base)
            if gp.get("outline") and gp.get("outline_width", 0) > 0:
                col = resolve(gp["outline"])
                w = max(1, int(round(gp["outline_width"]*scale)))
                dr.line(pts + [pts[0]], fill=col, width=w, joint="curve")
    # soft cast shadows, composited as one translucent overlay
    if shadows_from:
        shadows = Image.new("RGBA", img.size, (0, 0, 0, 0))
        sd = ImageDraw.Draw(shadows)
        for b in shadows_from:
            poly = b["poly"]; h = float(b["h"])
            if h <= 0: continue
            sx = -LIGHT[0]/LIGHT[2]*h
            sy = -LIGHT[1]/LIGHT[2]*h
            hull2 = convex_hull(poly + [(x+sx, y+sy) for x, y in poly])
            pts = project_ground([(x, y, 0.17) for x, y in hull2])
            if len(pts) >= 3:
                sd.polygon(pts, fill=(38, 55, 66, 34))
        shadows = shadows.filter(ImageFilter.GaussianBlur(radius=1.3*scale))
        img.paste(Image.alpha_composite(img.convert("RGBA"), shadows).convert("RGB"), (0, 0))
    return img


def render_camera_painter(S, cam, title="", subtitle="", caption="", north=False, hide_tree_fn=None,
                  shadows=None, view_id=""):
    t0 = time.time()
    bg_top = np.array([228, 237, 242], dtype=np.float32)
    bg_bot = np.array([249, 246, 239], dtype=np.float32)
    W, H = cam.W, cam.H
    ygrad = np.linspace(0, 1, H, dtype=np.float32)[:, None, None]
    bg = (bg_top[None, None, :]*(1-ygrad) + bg_bot[None, None, :]*ygrad)
    bg = np.repeat(bg, W, axis=1).astype(np.uint8)
    img = Image.fromarray(bg, "RGB")
    draw_ground_pass(img, S, cam, shadows_from=shadows)
    dr = ImageDraw.Draw(img)
    mats = {k: color_rgb(v) for k, v in S.materials.items()}
    scale = cam.ss

    def draw_face(verts, mat, outline=True, line_px=1.0):
        cs = []
        for p in verts:
            c = cam.to_cam(p)
            if c[2] <= 0.25:
                return
            cs.append(c)
        pts = [cam.project_cam(c) for c in cs]
        if any(q is None for q in pts):
            return
        xy = [(q[0], q[1]) for q in pts]
        # two-sided geometric normal for shading
        n = _cross(vsub(verts[1], verts[0]), vsub(verts[2], verts[0]))
        ln = math.sqrt(n[0]*n[0]+n[1]*n[1]+n[2]*n[2])
        if ln < 1e-10:
            return
        n = (n[0]/ln, n[1]/ln, n[2]/ln)
        ctr = tuple((verts[0][i]+verts[1][i]+verts[2][i]+verts[-1][i])/4.0 for i in range(3))
        if vdot(n, vsub(cam.eye, ctr)) < 0:
            n = (-n[0], -n[1], -n[2])
        ndl = max(0.0, n[0]*LIGHT[0]+n[1]*LIGHT[1]+n[2]*LIGHT[2])
        # warm/cool ambient + diffuse; less contrast for vegetation
        shade = 0.635 + 0.415*ndl + 0.035*n[2]
        if mat.startswith("leaf") or mat.startswith("hedge"):
            shade = 0.66 + 0.36*ndl + 0.035*n[2]
        base = mats[mat]
        col = shade_color(base, shade)
        dr.polygon(xy, fill=col)
        if outline:
            out = tuple(max(0, int(c*0.82)) for c in col)
            dr.line(xy + [xy[0]], fill=out, width=max(1, int(round(line_px*scale))), joint="curve")

    # gather objects and instanced trees
    # Merge all sub-parts of each building (identified by meta['id']) into one
    # painter item, so roof slabs/PV/walls of the same building cannot reorder
    # across each other. Other scene objects keep their own item.
    merged = {}
    for o in S.objects.values():
        if not o.faces:
            continue
        key = ("bld", o.meta.get("id")) if (o.kind == "building" and o.meta.get("id")) else ("obj", o.name)
        if key not in merged:
            merged[key] = {"faces": [], "name": o.name}
        merged[key]["faces"].extend(o.faces)
    items = []
    for key, rec in merged.items():
        centers = []
        for f in rec["faces"]:
            c = cam.to_cam(f.verts[0])
            if c[2] > 0.2:
                centers.append(c[2])
        if centers:
            items.append((sum(centers)/len(centers), "faces", rec["faces"]))
    if S.tree_instances and hide_tree_fn is not True:
        for inst in S.tree_instances:
            if hide_tree_fn and hide_tree_fn(inst):
                continue
            faces = tree_world_faces(inst)
            c = cam.project((inst["x"], inst["y"], inst["z"]+3.5*inst["scale"]))
            if c is None:
                continue
            # approximate tree centre depth
            zc = cam.to_cam((inst["x"], inst["y"], inst["z"]+2.5))[2]
            items.append((zc, "tree", (faces, inst)))
    items.sort(key=lambda t: t[0], reverse=True)

    for depth_key, kind, payload in items:
        if kind == "faces":
            allfaces = payload
            faces_sorted = []
            for f in allfaces:
                pts = [cam.to_cam(p) for p in f.verts]
                if any(p[2] <= 0.2 for p in pts):
                    continue
                zc = sum(p[2] for p in pts)/len(pts)
                faces_sorted.append((zc, f))
            faces_sorted.sort(key=lambda t: t[0], reverse=True)
            for _, f in faces_sorted:
                draw_face(f.verts, f.mat, outline=f.outline, line_px=0.95)
        else:
            faces, inst = payload
            pf = []
            for mat, verts in faces:
                pts = [cam.to_cam(p) for p in verts]
                if any(p[2] <= 0.2 for p in pts):
                    continue
                zc = sum(p[2] for p in pts)/len(pts)
                pf.append((zc, mat, verts))
            pf.sort(key=lambda t: t[0], reverse=True)
            for _, mat, verts in pf:
                draw_face(verts, mat, outline=False)
    # downsample
    if scale != 1:
        img = img.resize((cam.width, cam.height), Image.Resampling.LANCZOS)
    img = add_annotation(img, cam, title, subtitle, caption, north, view_id)
    print(f"rendered {view_id or title}: {cam.width}x{cam.height} in {time.time()-t0:.1f}s")
    return img


def render_camera(S, cam, title="", subtitle="", caption="", north=False, hide_tree_fn=None,
                  shadows=None, view_id=""):
    """Z-buffered software raster renderer (supersampled, flat-shaded, no textures)."""
    t0 = time.time()
    bg_top = np.array([226, 236, 242], dtype=np.float32)
    bg_bot = np.array([250, 246, 238], dtype=np.float32)
    W, H = cam.W, cam.H
    ygrad = np.linspace(0, 1, H, dtype=np.float32)[:, None, None]
    bg = (bg_top[None, None, :]*(1-ygrad) + bg_bot[None, None, :]*ygrad)
    bg = np.repeat(bg, W, axis=1).astype(np.uint8)
    img = Image.fromarray(bg, "RGB")
    draw_ground_pass(img, S, cam, shadows_from=shadows)
    arr = np.array(img, dtype=np.uint8)
    zbuf = np.full((H, W), np.inf, dtype=np.float32)
    mats = {k: color_rgb(v) for k, v in S.materials.items()}
    near = 0.22

    def tri_raster(p0, p1, p2, color):
        x0, y0, z0 = p0; x1, y1, z1 = p1; x2, y2, z2 = p2
        minx = max(int(math.floor(min(x0, x1, x2))), 0)
        maxx = min(int(math.ceil(max(x0, x1, x2))), W-1)
        miny = max(int(math.floor(min(y0, y1, y2))), 0)
        maxy = min(int(math.ceil(max(y0, y1, y2))), H-1)
        if maxx < minx or maxy < miny:
            return
        den = (y1-y2)*(x0-x2) + (x2-x1)*(y0-y2)
        if abs(den) < 1e-8:
            return
        xs = np.arange(minx, maxx+1, dtype=np.float32) + 0.5
        ys = np.arange(miny, maxy+1, dtype=np.float32) + 0.5
        X, Y = np.meshgrid(xs, ys)
        w0 = ((y1-y2)*(X-x2) + (x2-x1)*(Y-y2)) / den
        w1 = ((y2-y0)*(X-x2) + (x0-x2)*(Y-y2)) / den
        w2 = 1.0 - w0 - w1
        inside = (w0 >= -1e-5) & (w1 >= -1e-5) & (w2 >= -1e-5)
        if not inside.any():
            return
        depth = (w0*z0 + w1*z1 + w2*z2).astype(np.float32)
        subz = zbuf[miny:maxy+1, minx:maxx+1]
        upd = inside & (depth < subz - 0.0002)
        if not upd.any():
            return
        subz[upd] = depth[upd]
        suba = arr[miny:maxy+1, minx:maxx+1]
        suba[upd] = color

    def draw_face(verts, mat, outline=True, line_px=1.0):
        # camera-space near-plane clipping (Sutherland-Hodgman)
        cs = [cam.to_cam(p) for p in verts]
        clipped = []
        n = len(cs)
        for i in range(n):
            a = cs[i]; b = cs[(i+1) % n]
            ain = a[2] >= near; bin_ = b[2] >= near
            if ain:
                clipped.append(a)
            if ain != bin_:
                t = (near - a[2]) / (b[2] - a[2])
                clipped.append((a[0]+(b[0]-a[0])*t, a[1]+(b[1]-a[1])*t, near))
        if len(clipped) < 3:
            return
        # lighting from original geometry normal (two-sided relative to camera)
        ctr = tuple(sum(p[i] for p in verts)/len(verts) for i in range(3))
        nrm = _cross(vsub(verts[1], verts[0]), vsub(verts[2], verts[0]))
        ln = math.sqrt(nrm[0]**2+nrm[1]**2+nrm[2]**2)
        if ln < 1e-10:
            return
        nrm = (nrm[0]/ln, nrm[1]/ln, nrm[2]/ln)
        if vdot(nrm, vsub(cam.eye, ctr)) < 0:
            nrm = (-nrm[0], -nrm[1], -nrm[2])
        ndl = max(0.0, nrm[0]*LIGHT[0]+nrm[1]*LIGHT[1]+nrm[2]*LIGHT[2])
        shade = 0.67 + 0.385*ndl + 0.035*nrm[2]
        if mat.startswith("leaf") or mat.startswith("hedge"):
            shade = 0.69 + 0.335*ndl + 0.035*nrm[2]
        col = shade_color(mats[mat], shade)
        proj = [cam.project_cam(c) for c in clipped]
        if any(p is None for p in proj):
            return
        p0 = proj[0]
        for i in range(1, len(proj)-1):
            tri_raster(p0, proj[i], proj[i+1], col)

    # draw every 3D face; z-buffer resolves all overlaps exactly
    for o in S.objects.values():
        for f in o.faces:
            draw_face(f.verts, f.mat, outline=f.outline)
    if S.tree_instances and hide_tree_fn is not True:
        for inst in S.tree_instances:
            if hide_tree_fn and hide_tree_fn(inst):
                continue
            for mat, verts in tree_world_faces(inst):
                draw_face(verts, mat, outline=False)
    img = Image.fromarray(arr, "RGB")
    if cam.ss != 1:
        img = img.resize((cam.width, cam.height), Image.Resampling.LANCZOS)
    img = add_annotation(img, cam, title, subtitle, caption, north, view_id)
    print(f"rendered {view_id or title}: {cam.width}x{cam.height} in {time.time()-t0:.1f}s")
    return img


def get_font(size, bold=False):
    for p in ([FONT_BOLD, FONT_REG] if bold else [FONT_REG]):
        try:
            return ImageFont.truetype(p, size)
        except Exception:
            pass
    return ImageFont.load_default()


def add_annotation(img, cam, title, subtitle, caption, north, view_id):
    W, H = img.size
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    # top-left title card
    x0, y0 = 46, 38
    title_font = get_font(42 if W >= 1800 else 34, bold=True)
    sub_font = get_font(22 if W >= 1800 else 18, bold=False)
    tw = d.textlength(title, font=title_font)
    sw = d.textlength(subtitle, font=sub_font)
    card_w = int(max(tw, sw) + 56)
    d.rounded_rectangle((x0, y0, x0+card_w, y0+114), radius=10, fill=(249, 248, 244, 226))
    d.rectangle((x0, y0+10, x0+7, y0+104), fill=(170, 103, 86, 255))
    d.text((x0+26, y0+12), title, font=title_font, fill=(43, 51, 55, 255))
    d.text((x0+28, y0+72), subtitle, font=sub_font, fill=(82, 91, 93, 255))
    # bottom caption strip
    mark = "资料复原示意 · 非测绘成果 · 2026-12"
    cap_font = get_font(19 if W >= 1800 else 16)
    if d.textlength(caption, font=cap_font) + d.textlength(mark, font=cap_font) + 170 > W:
        cap_font = get_font(17 if W >= 1800 else 14)
    if d.textlength(caption, font=cap_font) + d.textlength(mark, font=cap_font) + 140 > W:
        # keep both texts legible: drop the right-hand mark on very narrow previews
        mark = "资料复原示意"
    d.rectangle((0, H-54, W, H), fill=(241, 239, 233, 225))
    d.text((48, H-39), caption, font=cap_font, fill=(66, 73, 75, 255))
    # small mark right
    mw = d.textlength(mark, font=cap_font)
    d.text((W-48-mw, H-39), mark, font=cap_font, fill=(112, 117, 115, 255))
    # north arrow derived from world +Y projection
    if north:
        cxp, cyp, R = W-98, 92, 42
        d.ellipse((cxp-R, cyp-R, cxp+R, cyp+R), fill=(249, 248, 244, 225), outline=(110, 118, 119, 255), width=2)
        p0 = cam.project(cam.target)
        p1 = cam.project(vadd(cam.target, (0.0, 70.0, 0.0)))
        if p0 and p1:
            dx, dy = p1[0]-p0[0], p1[1]-p0[1]
            l = math.hypot(dx, dy) or 1.0
            ux, uy = dx/l, dy/l
            tip = (cxp+ux*25, cyp+uy*25)
            left = (cxp-uy*9-ux*5, cyp+ux*9-uy*5)
            right = (cxp+uy*9-ux*5, cyp-ux*9-uy*5)
            d.polygon([tip, left, right], fill=(171, 94, 72, 255))
            nf = get_font(20, bold=True)
            d.text((cxp+ux*33-8, cyp+uy*33-12), "N", font=nf, fill=(54, 62, 64, 255))
    res = Image.alpha_composite(img.convert("RGBA"), ov).convert("RGB")
    return res


def _mul(a,b): return (a[0]*b[0]+a[1]*b[1]+a[2]*b[2])

def tree_world_faces(inst):
    """Renderer-only low-poly trees (mirrors the 3 instanced prototypes in GLB)."""
    x,y,z=inst.get("x",0.0),inst.get("y",0.0),inst.get("z",0.0)
    s=float(inst.get("scale",1.0)); rot=float(inst.get("rot",0.0)); v=int(inst.get("variant",0))%3
    ca,sa=math.cos(rot),math.sin(rot)
    def P(lx,ly,lz): return (x+(ca*lx-sa*ly)*s,y+(sa*lx+ca*ly)*s,z+lz*s)
    faces=[]
    # tapered trunk (4 sides + no bottom)
    tw=0.19; th=3.0 + 0.4*v
    lo=[P(-tw,-tw,0),P(tw,-tw,0),P(tw,tw,0),P(-tw,tw,0)]; hi=[P(-tw*.65,-tw*.65,th),P(tw*.65,-tw*.65,th),P(tw*.65,tw*.65,th),P(-tw*.65,tw*.65,th)]
    for i in range(4):
        j=(i+1)%4; faces.append(("trunk",[lo[i],lo[j],hi[j],hi[i]]))
    leaf=("leaf_a","leaf_b","leaf_c")[v]
    if v==0:   # broad spreading deciduous: two stacked dodeca-like crowns
        levels=[(th*0.72,3.1,2.8,7),(th*1.10+2.6,2.45,2.3,7),(th*0.95+4.7,1.55,1.7,6)]
    elif v==1: # tall oval crown
        levels=[(th*0.85,2.25,2.35,7),(th*0.85+2.2,2.05,2.15,7),(th*0.85+4.15,1.55,1.85,6),(th*0.85+5.7,0.95,1.25,6)]
    else:      # conical / layered camphor-like crown
        levels=[(th*0.7,3.05,1.1,8),(th*0.7+1.65,2.55,1.45,8),(th*0.7+3.25,1.85,1.6,8),(th*0.7+4.7,1.05,1.35,7)]
    for zc,rx,ry,n in levels:
        bottom=[P(rx*math.cos(2*math.pi*i/n), ry*math.sin(2*math.pi*i/n),zc) for i in range(n)]
        mid=[P(rx*1.02*math.cos(2*math.pi*(i+.5)/n), ry*1.02*math.sin(2*math.pi*(i+.5)/n),zc+ry*1.05) for i in range(n)]
        apex=P(0,0,zc+ry*2.05)
        for i in range(n):
            j=(i+1)%n; faces.append((leaf,[bottom[i],bottom[j],mid[i]])); faces.append((leaf,[bottom[j],mid[j],mid[i]])); faces.append((leaf,[mid[i],mid[j],apex]))
    return faces


def _scene_anchor(S, bid, default=(0.0,0.0)):
    a=S.meta.get("anchors",{}) if isinstance(S.meta,dict) else {}
    if bid in a:
        v=a[bid]; return float(v[0]),float(v[1])
    xs=[]; ys=[]
    for o in S.objects.values():
        if o.meta.get("id")==bid:
            for f in o.faces:
                for v in f.verts: xs.append(v[0]); ys.append(v[1])
    if xs: return sum(xs)/len(xs),sum(ys)/len(ys)
    return default


def build_views(S, D, width=2000, height=1250, preview=False):
    ss = 1 if preview else 2
    # anchors (world metres; +X east, +Y north)
    lib = _scene_anchor(S,"HZ-S-20")
    gate = _scene_anchor(S,"HZ-S-33",(lib[0],lib[1]-260))
    gym = _scene_anchor(S,"HZ-N-05",(lib[0]+25,lib[1]+300))
    track = S.meta.get("anchors",{}).get("track_center",[gym[0]+96.0,gym[1]+8.0]) if isinstance(S.meta,dict) else [gym[0]+96.0,gym[1]+8.0]
    plaza = S.meta.get("anchors",{}).get("plaza_center",[lib[0],lib[1]-46.0]) if isinstance(S.meta,dict) else [lib[0],lib[1]-46.0]
    # fit points: campus boundary + tall roof points
    fit_pts=[]
    cw = S.meta.get("campus_world") if isinstance(S.meta,dict) else None
    if cw:
        fit_pts += [(p[0],p[1],0.0) for p in cw]
    else:
        for gp in S.ground:
            if gp.get("group") in ("terrain","site","boundary") or "boundary" in gp.get("name","").lower():
                fit_pts += [(p[0],p[1],p[2]) for p in gp["pts"]]
    for o in S.objects.values():
        if o.kind=="building":
            for f in o.faces:
                for v in f.verts:
                    if v[2] > 12: fit_pts.append(v)
    if not fit_pts:
        fit_pts=[(p[0],p[1],0.0) for gp in S.ground for p in gp["pts"]]
    xs=[p[0] for p in fit_pts]; ys=[p[1] for p in fit_pts]
    cx,cy=(min(xs)+max(xs))/2,(min(ys)+max(ys))/2
    target=(cx,cy+10.0,4.0)
    eye_dir=(0.52,-0.80,0.64)
    eye,_=auto_frame(eye_dir,target,30.0,width,height,fit_pts,margin=0.038)

    views=[]
    def V(key,eye,target,fov,title,subtitle,caption,north=False,shadow=True,hide=None,ssv=None):
        return dict(key=key,cam=Camera(eye,target,fov,width,height,ssv or ss),title=title,subtitle=subtitle,caption=caption,north=north,view_id=key,shadow=shadow,hide_trees=hide)
    T="浙江树人学院 · 杭州拱宸桥校区"
    views.append(V("01_overview",eye,target,30.0,T,"01 校园整体鸟瞰｜南北校区总览 · 资料复原示意",
        "南北校区与舟山东路｜OSM边界内48个建筑轮廓（南33+北15）｜层数/高度为有依据推定或示意，非测绘",north=True))
    # 02 south gate: 44m south-east of gatehouse, modest drone height
    ex,ey=gate[0]+10.0,gate[1]-47.0
    views.append(V("02_south_entrance",(ex,ey,8.8),(gate[0]-1.0,gate[1]+24.0,7.6),41.0,T,"02 校园入口｜南校区南门 · 树人街8号",
        "南门门卫室、入口树阵、校前广场与中轴引导为示意｜未复制校名/校徽/题字｜轴线向北通往图信中心",shadow=True,
        hide=lambda inst: abs(inst["x"]-gate[0])<14 and abs(inst["y"]-(gate[1]-10))<16))
    # 03 core: library + 树人广场 + teaching courtyard, from SE aerial
    views.append(V("03_core_cluster",(lib[0]+108.0,lib[1]-156.0,92.0),(lib[0]-10.0,lib[1]-38.0,12.0),35.0,T,"03 核心建筑组团｜图信中心（图书馆）· 树人广场 · 教学院落",
        "中轴院落与六栋教学主楼的空间关系｜图信中心11层为官方文字，塔楼/裙房形体与庭院铺装为示意",shadow=True,
        hide=lambda inst: abs(inst["x"]-lib[0])<68 and lib[1]-108<inst["y"]<lib[1]+25))
    # 04 teaching courtyard: low aerial from south
    views.append(V("04_teaching_courtyard",(lib[0]+8.0,gate[1]+18.0,55.0),(lib[0]-2.0,lib[1]-104.0,9.0),39.0,T,"04 教学区｜A1–A4 · B1–B2 教学主楼与中轴庭院",
        "六栋教学主楼名称按官方位置图相对拓扑推定｜灰瓦坡顶、白墙、红棕基座与统一窗列节奏为示意｜层数未获图纸核实",shadow=True,
        hide=lambda inst: abs(inst["x"]-lib[0])<48 and gate[1]+15<inst["y"]<lib[1]-45))
    # 05 west living: southwest aerial toward west dorm cluster & canteen
    west=S.meta.get("anchors",{}).get("west_living",[lib[0]-125.0,lib[1]-45.0]) if isinstance(S.meta,dict) else [lib[0]-125.0,lib[1]-45.0]
    views.append(V("05_west_living",(west[0]+48.0,west[1]-96.0,58.0),(west[0]+6.0,west[1]+8.0,8.0),40.0,T,"05 生活区｜西区宿舍 · 树人之家食堂 · 树人礼堂",
        "树人之家/礼堂为公开位置图拓扑推定｜宿舍阳台、空调机位、屋顶檐口为示意｜西区建筑名称与层数待核",shadow=True))
    # 06 sports north: from SE showing arena + track + grandstand
    tmid=((gym[0]+track[0])/2.0,(gym[1]+track[1])/2.0)
    views.append(V("06_north_sports",(tmid[0]+165.0,tmid[1]-155.0,92.0),(tmid[0]-4.0,tmid[1]+2.0,8.5),36.0,T,"06 体育区｜体育馆 · 田径场 · 西侧看台",
        "北校区体育馆与标准田径场为公开生活地图/影像互证｜跑道、草坪、看台与馆体细部为示意，非施工图",shadow=True,
        hide=lambda inst: abs(inst["x"]-tmid[0])<95 and abs(inst["y"]-tmid[1])<95 and inst["z"]>0))
    # 07 library front elevation: from due south, slightly elevated
    views.append(V("07_library_front",(lib[0]+2.0,lib[1]-146.0,27.0),(lib[0],lib[1]+4.0,24.0),36.0,T,"07 重点建筑正立面｜图信中心（图书馆）南向主立面",
        "官方公众号称图信中心十一层；图中塔楼、裙房、柱廊、玻璃中庭、竖向石材肋与屋顶构架为基于公开形象的示意，不是测绘图",shadow=True,
        hide=lambda inst: abs(inst["x"]-lib[0])<68 and lib[1]-150<inst["y"]<lib[1]+42))
    # 08 library oblique closeup
    views.append(V("08_library_oblique",(lib[0]+96.0,lib[1]-124.0,63.0),(lib[0]-4.0,lib[1]+4.0,20.0),36.0,T,"08 重点建筑斜视近景｜图信中心入口、幕墙层次与屋顶",
        "南立面柱廊/玻璃幕墙/中央斜顶与东侧退台细节为示意｜未复制校名文字或校徽｜周边前景树在视图中隐藏，模型内保留",shadow=True,
        hide=lambda inst: abs(inst["x"]-lib[0])<70 and lib[1]-132<inst["y"]<lib[1]+42))
    # 09 north campus overview
    north_c=((gym[0]+track[0])/2.0-18.0,(gym[1]+track[1])/2.0+8.0)
    views.append(V("09_north_campus",(north_c[0]+172.0,north_c[1]-176.0,112.0),(north_c[0],north_c[1],6.0),36.0,T,"09 北校区鸟瞰｜体育馆、田径场与北侧综合主楼组团",
        "综合主楼/致勤组团、生活服务与教学辅助楼名称多为推定性线索；单体对应与层数待核实｜北校区道路、运动场为示意",shadow=True))
    # 10 human axis from south gate toward library
    eyeh=(gate[0]+3.0,gate[1]+66.0,1.68)
    views.append(V("10_human_axis",eyeh,(lib[0],lib[1]+10.0,24.0),44.0,T,"10 人视高度｜南门中轴院落望向图信中心",
        "视高约1.68m｜林荫轴线、绿篱、座椅与灯具为示意布置，不代表逐株/逐件实测｜塔楼主立面构成对景",shadow=False))
    # 11 arena close-up (optional extra)
    views.append(V("11_arena_closeup",(gym[0]-88.0,gym[1]-100.0,38.0),(gym[0]-4.0,gym[1]+2.0,12.0),37.0,T,"11 体育馆近景｜西看台、拱形屋面与入口门厅",
        "体育馆位置由官方生活地图与卫星形态互证；拱壳形式、采光带、立面与入口为示意，非施工图",shadow=True,
        hide=lambda inst: abs(inst["x"]-gym[0])<65 and abs(inst["y"]-gym[1])<60 and inst["z"]>0))
    return views


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="", help="comma separated view keys or prefixes, e.g. 01,04")
    ap.add_argument("--width", type=int, default=2000)
    ap.add_argument("--height", type=int, default=1250)
    ap.add_argument("--preview", action="store_true")
    ap.add_argument("--ss", type=int, default=0)
    args = ap.parse_args()
    S, D = hz_build.build_scene(), None
    if isinstance(S, tuple): S, D = S
    # safe material defaults if modeler omitted renderer-only materials
    for k,v in {"leaf_a":"#5F8064","leaf_b":"#6F906B","leaf_c":"#54775A","trunk":"#786957"}.items(): S.materials.setdefault(k,v)
    outdir = PREVIEW if args.preview else VIEWS
    outdir.mkdir(parents=True, exist_ok=True)
    views = build_views(S, D, args.width, args.height, preview=args.preview)
    # shadows from building footprints in world coordinates
    shadows = S.meta.get("shadows") if isinstance(S.meta,dict) else None
    if not shadows:
        shadows=[]
        for o in S.objects.values():
            if o.kind=="building" and o.meta.get("id"):
                pts=[]
                for f in o.faces:
                    for v in f.verts: pts.append((v[0],v[1]))
                if pts:
                    # approximate footprint hull from points below 1.2m
                    low=[]
                    for f in o.faces:
                        if all(v[2] < 2.0 for v in f.verts):
                            for v in f.verts: low.append((v[0],v[1]))
                    if len(low)>=3:
                        from hz_scene import convex_hull
                        shadows.append({"poly":convex_hull(low),"h":float(o.meta.get("height_m",18.0))})
    if args.ss and not args.preview:
        for v in views:
            c=v["cam"]; c.ss=args.ss; c.W,c.H=c.width*c.ss,c.height*c.ss; c.focal=(c.H/2.0)/math.tan(c.fov_y/2.0); c.cx,c.cy=c.W/2.0,c.H/2.0
    selected=[v for v in views if not args.only or any(v["key"].startswith(x.strip()) for x in args.only.split(","))]
    if not selected:
        selected=[v for v in views if any(v["key"].startswith(x.strip().zfill(2)) for x in args.only.split(","))]
    for v in selected:
        img=render_camera(S,v["cam"],v["title"],v["subtitle"],v["caption"],v["north"],hide_tree_fn=v.get("hide_trees"),shadows=shadows if v.get("shadow") else None,view_id=v["view_id"])
        suffix="_preview" if args.preview else ""
        img.save(outdir/f"{v['key']}{suffix}.png",optimize=True)


if __name__ == "__main__":
    main()
