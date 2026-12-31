#!/usr/bin/env python3
"""
New Year 2027 Countdown LIVE generator (1280x720, CPU-light).
Modes:
  preview : 32s compressed test mp4 proving all phases
  stream  : realtime RTMP to YouTube, key from STREAM_KEY env only (never printed)
  frames  : save QC stills of each phase
Timeline (Asia/Dhaka): mini-midnights 22:00 China/Singapore/Philippines,
23:00 Thailand/Vietnam/Jakarta, 23:30 Myanmar, 00:00 Bangladesh (BIG),
00:15 Nepal, 00:30 India/Sri Lanka, 01:00 Pakistan, end 01:03.
"""
import argparse, math, os, random, signal, subprocess, sys, threading, time
from datetime import datetime, timedelta, timezone
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

W, H, FPS = 1280, 720, 24
DHAKA = timezone(timedelta(hours=6))
MIDNIGHT = datetime(2027, 1, 1, 0, 0, 0, tzinfo=DHAKA)
END = datetime(2027, 1, 1, 1, 3, 0, tzinfo=DHAKA)
NAVY = (7, 11, 31); GOLD = (255, 200, 87); CYAN = (80, 225, 255)
PINK = (255, 105, 180); WHITE = (245, 248, 255)
EVENTS = [  # (dhaka time, label, big?)
    (datetime(2026,12,31,22,0,tzinfo=DHAKA), "CHINA • SINGAPORE • PHILIPPINES", False),
    (datetime(2026,12,31,23,0,tzinfo=DHAKA), "THAILAND • VIETNAM • JAKARTA", False),
    (datetime(2026,12,31,23,30,tzinfo=DHAKA), "MYANMAR", False),
    (MIDNIGHT, "BANGLADESH", True),
    (datetime(2027,1,1,0,15,tzinfo=DHAKA), "NEPAL", False),
    (datetime(2027,1,1,0,30,tzinfo=DHAKA), "INDIA • SRI LANKA", False),
    (datetime(2027,1,1,1,0,tzinfo=DHAKA), "PAKISTAN", False),
]
PROMPTS = ["ROLL CALL: Type your country in the chat!",
           "What is your wish for 2027?",
           "Best memory of 2026? Tell us!",
           "One word for your 2027 resolution?",
           "Guess: which country celebrates NEXT?",
           "POLL: Fireworks or family dinner tonight?",
           "Want a shoutout? Type SHOUTOUT + your name!",
           "Stay for the MIDNIGHT SURPRISE at 12:00!",
           "POLL: Tea or coffee for the countdown?",
           "Tag someone you want to wish Happy New Year!"]
GREETINGS = [("HAPPY NEW YEAR 2027!", None), ("শুভ নববর্ষ ২০২৭!", "bn"),
             ("नया साल मुबारक हो!", "hi"), ("كل عام وأنتم بخير", "ar"),
             ("¡Feliz Año Nuevo 2027!", None)]
FDIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts")
SYSF = "/usr/share/fonts/truetype"
def font(name, size):
    paths = {"anton": f"{FDIR}/Anton-Regular.ttf",
             "bold": f"{SYSF}/dejavu/DejaVuSans-Bold.ttf",
             "reg": f"{SYSF}/dejavu/DejaVuSans.ttf",
             "bn": f"{FDIR}/HindSiliguri-Bold.ttf",
             "hi": f"{SYSF}/noto/NotoSansDevanagari-Bold.ttf",
             "ar": f"{SYSF}/noto/NotoSansArabic-Bold.ttf"}
    p = paths.get(name, paths["bold"])
    if not os.path.exists(p): p = paths["bold"]
    return ImageFont.truetype(p, size)

# ---------- background ----------
def make_bg():
    rng = np.random.default_rng(2027)
    top = np.array(NAVY, float); mid = np.array((26, 18, 64), float)
    hor = np.array((72, 32, 92), float)
    img = np.zeros((H, W, 3), float)
    for y in range(H):
        t = y / H
        img[y, :, :] = top + (mid - top) * (t / .65) if t < .65 else \
            mid + (hor - mid) * ((t - .65) / .35)
    # horizon glow
    yy = np.arange(H)[:, None, None]
    img += np.exp(-((yy - 600) ** 2) / (2 * 70 ** 2)) * np.array([46, 22, 30])
    im = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8))
    d = ImageDraw.Draw(im, "RGBA")
    for _ in range(170):  # stars
        x, y = rng.integers(0, W), int(rng.random() ** 1.6 * 560)
        r = rng.choice([1, 1, 1, 2]); a = int(rng.integers(50, 160))
        d.ellipse([x-r, y-r, x+r, y+r], fill=(255, 255, 240, a))
    # moon glow top-right
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0)); gd = ImageDraw.Draw(glow)
    gd.ellipse([1050, 28, 1190, 168], fill=(255, 240, 190, 90))
    im = Image.alpha_composite(im.convert("RGBA"), glow.filter(ImageFilter.GaussianBlur(38)))
    d = ImageDraw.Draw(im, "RGBA")
    d.ellipse([1082, 56, 1158, 132], fill=(255, 246, 214, 255))
    d.ellipse([1062, 46, 1134, 124], fill=(16, 16, 48, 255))  # crescent cut
    # skyline
    x = -10; r2 = random.Random(7)
    while x < W + 20:
        bw = r2.randint(38, 92); bh = r2.randint(40, 105)
        d.rectangle([x, H - bh, x + bw, H], fill=(5, 7, 22, 255))
        for _ in range(bw * bh // 260):
            wx, wy = x + r2.randint(5, bw - 9), H - bh + r2.randint(8, bh - 12)
            c = r2.choice([(255, 200, 87), (160, 230, 255), (255, 240, 200)])
            d.rectangle([wx, wy, wx + 4, wy + 6], fill=c + (r2.randint(120, 255),))
        x += bw + r2.randint(2, 10)
    d.rectangle([0, H - 26, W, H], fill=(4, 5, 16, 255))
    return im

BG = make_bg()
_cache = {}
def text_img(text, fnt, color, glow=None, pad=26):
    key = (text, fnt.size, fnt.path, color, glow, pad)
    if key in _cache: return _cache[key]
    tmp = Image.new("RGBA", (10, 10)); d = ImageDraw.Draw(tmp)
    bb = d.textbbox((0, 0), text, font=fnt)
    w, h = bb[2] - bb[0] + pad * 2, bb[3] - bb[1] + pad * 2
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    if glow:
        gl = Image.new("RGBA", (w, h), (0, 0, 0, 0)); gd = ImageDraw.Draw(gl)
        gd.text((pad - bb[0], pad - bb[1]), text, font=fnt, fill=glow + (255,))
        im = Image.alpha_composite(im, gl.filter(ImageFilter.GaussianBlur(14)))
        d = ImageDraw.Draw(im)
    d.text((pad - bb[0], pad - bb[1]), text, font=fnt, fill=color + (255,))
    if len(_cache) > 240: _cache.clear()
    _cache[key] = im; return im

def paste_center(base, im, cx, cy, alpha=1.0):
    if alpha < 1.0:
        im = im.copy(); im.putalpha(im.split()[3].point(lambda a: int(a * alpha)))
    base.alpha_composite(im, (int(cx - im.width / 2), int(cy - im.height / 2)))


# ---------- Per-unit premium digit transitions ----------
# HOURS: Premium 1 Golden Particle Morph. MINUTES: Premium 2 Neon Light
# Trail Draw. SECONDS: Effect 6 Crystal Shatter (glass digit cracks, shards fly/spin, new digit forms).
_MIX = {}
def _mix_assets(size, cell_w, colon_w, cell_h):
    key = (size, cell_w, colon_w, cell_h)
    if key in _MIX: return _MIX[key]
    fnt = font("anton", size)
    def mask(ch, w):
        img = Image.new("L", (w, cell_h), 0); d = ImageDraw.Draw(img)
        bb = d.textbbox((0, 0), ch, font=fnt)
        d.text(((w-(bb[2]-bb[0]))//2-bb[0], (cell_h-(bb[3]-bb[1]))//2-bb[1]),
               ch, font=fnt, fill=255)
        return img
    def sprite(m):
        a = np.asarray(m).astype(np.float32)/255.0; h, w = a.shape
        t = np.linspace(0, 1, h)[:, None]
        top = np.array([255, 242, 196], float); mid = np.array([255, 196, 80], float)
        bot = np.array([80, 220, 255], float)
        rgb = np.where(t < .55, top + (mid-top)*(t/.55), mid + (bot-mid)*((t-.55)/.45))[:, None, :]
        rgb = np.broadcast_to(rgb, (h, w, 3)).copy()
        rgb += np.clip(a-.55, 0, 1)[:, :, None]*55
        return Image.fromarray(np.dstack([np.clip(rgb,0,255), a*255]).astype(np.uint8), "RGBA")
    def glow(s):
        a = s.split()[3].filter(ImageFilter.GaussianBlur(13)).point(lambda v: int(v*.62))
        g = Image.new("RGBA", s.size, (70, 215, 255, 0)); g.putalpha(a); return g
    masks = {c: mask(c, cell_w) for c in "0123456789"}
    sprites = {c: sprite(m) for c, m in masks.items()}
    sprites[":"] = sprite(mask(":", colon_w))
    glows = {c: glow(s) for c, s in sprites.items()}
    points, edges = {}, {}
    for c, m in masks.items():
        a = np.asarray(m); ys, xs = np.nonzero(a > 110)
        r = np.random.default_rng(100+ord(c)); n = 430
        idx = r.choice(len(xs), size=n, replace=len(xs) < n)
        pts = np.stack([xs[idx]+r.uniform(-1.5,1.5,n), ys[idx]+r.uniform(-1.5,1.5,n)], 1).astype(np.float32)
        cen = np.array([cell_w/2, cell_h/2], np.float32); rel = pts-cen
        order = np.argsort(np.arctan2(rel[:,1], rel[:,0])*1000 + np.hypot(rel[:,0], rel[:,1]))
        points[c] = pts[order]
        am = a > 110; edge = np.zeros_like(am)
        edge[1:-1,1:-1] = am[1:-1,1:-1] & (~am[:-2,1:-1] | ~am[2:,1:-1] | ~am[1:-1,:-2] | ~am[1:-1,2:])
        ey, ex = np.nonzero(edge)
        ep = np.stack([ex, ey], 1).astype(np.float32)
        used = np.zeros(len(ep), bool); cur = int(np.argmin(ep[:,1]))
        seq = [cur]; used[cur] = True
        for _ in range(len(ep)-1):
            dist = np.sum((ep-ep[cur])**2, 1); dist[used] = 1e18
            cur = int(np.argmin(dist)); used[cur] = True; seq.append(cur)
        path = ep[seq]
        edges[c] = path[np.linspace(0, len(path)-1, 300).astype(int)]
    assets = dict(sprites=sprites, glows=glows, points=points, edges=edges,
                  sizes=np.random.default_rng(3).uniform(.55, 1.55, 430))
    _MIX[key] = assets; return assets

def _paste_alpha(base, im, xy, alpha):
    if alpha <= .01: return
    if alpha < .99:
        im = im.copy(); im.putalpha(im.split()[3].point(lambda v: int(v*alpha)))
    base.alpha_composite(im, xy)

def draw_mixed_timer(im, cur, prev, p, cy, t_anim, size=150, cell_w=96, colon_w=44, cell_h=190):
    """cur/prev: same-length digit strings; p: 0..1 transition progress."""
    A = _mix_assets(size, cell_w, colon_w, cell_h)
    total_w = sum(colon_w if c == ":" else cell_w for c in cur)
    x = int(W/2 - total_w/2); y = int(cy - cell_h/2)
    e = p*p*(3-2*p)
    for pos_i, (ch, old) in enumerate(zip(cur, prev)):
        # HH:MM:SS -> hours/minutes/seconds; bare number = seconds
        unit = ("hours" if pos_i < 2 else "minutes" if pos_i < 5 else "seconds") if len(cur) == 8 else "seconds"
        w = colon_w if ch == ":" else cell_w
        if ch == ":":
            pulse = .72 + .28*math.sin(t_anim*2*math.pi)
            _paste_alpha(im, A["glows"][":"], (x, y), pulse*.8)
            _paste_alpha(im, A["sprites"][":"], (x, y), pulse)
        elif ch == old or p >= 1:
            pulse = .84 + .16*math.sin(t_anim*2.4)
            _paste_alpha(im, A["glows"][ch], (x, y), pulse)
            im.alpha_composite(A["sprites"][ch], (x, y))
        else:
            d = ImageDraw.Draw(im, "RGBA")
            if unit == "hours":
                # Premium 1 ONLY: golden particle morph with swirl
                _paste_alpha(im, A["sprites"][old], (x, y), (1-p)*.30)
                _paste_alpha(im, A["glows"][ch], (x, y), e*.55)
                a, b = A["points"][old], A["points"][ch]
                pos = a*(1-e) + b*e
                cen = np.array([cell_w/2, cell_h/2], np.float32); rel = pos-cen
                sw = math.sin(p*math.pi)*.55
                ang = np.arctan2(rel[:,1], rel[:,0]) + sw*(.6+.4*np.sin(np.arange(len(pos))*.7))
                rad = np.hypot(rel[:,0], rel[:,1])*(1+.16*math.sin(p*math.pi))
                pos = cen + np.stack([np.cos(ang)*rad, np.sin(ang)*rad], 1)
                pa = int(240*(.35+.65*math.sin(min(p*1.15,1)*math.pi/2)))
                sz = A["sizes"]*(.75+.65*math.sin(p*math.pi))*(size/150)
                for i in range(len(pos)):
                    px, py, r = x+pos[i,0], y+pos[i,1], float(sz[i])
                    col = (255,232,160) if i % 3 else (255,180,70)
                    d.ellipse([px-r, py-r, px+r, py+r], fill=col+(pa,))
                    if r > 2.2:
                        d.ellipse([px-r*2.2, py-r*2.2, px+r*2.2, py+r*2.2], fill=col+(int(pa*.18),))
                _paste_alpha(im, A["sprites"][ch], (x, y), max(0,(p-.55)/.45)*.97)
            elif unit == "minutes":
                # Premium 2 ONLY: neon light trail draws the new digit
                _paste_alpha(im, A["sprites"][old], (x, y), (1-p)*.30)
                _paste_alpha(im, A["glows"][ch], (x, y), e*.95)
                path = A["edges"][ch]
                upto = max(2, int(len(path)*(1-(1-min(p*1.25,1))**3)))
                pts = [(x+float(px), y+float(py)) for px, py in path[:upto]]
                for width, col, al in [(8,(40,190,255),65),(3,(120,240,255),175),(2,(255,255,255),255)]:
                    wd = max(1, int(width*size/150))
                    for i in range(1, len(pts)):
                        if math.hypot(pts[i][0]-pts[i-1][0], pts[i][1]-pts[i-1][1]) < 46*size/150:
                            d.line([pts[i-1], pts[i]], fill=col+(al,), width=wd)
                hx, hy = pts[-1]
                for r, al in [(13,45),(6,120),(3,255)]:
                    rr = r*size/150
                    d.ellipse([hx-rr, hy-rr, hx+rr, hy+rr], fill=(195,250,255,al))
                rng = np.random.default_rng(int(p*997)+11)
                for _ in range(18):
                    sx, sy = hx+rng.normal(0,16), hy+rng.normal(0,16); rr = rng.uniform(1,2.6)
                    d.ellipse([sx-rr, sy-rr, sx+rr, sy+rr], fill=(140,240,255,210))
                _paste_alpha(im, A["sprites"][ch], (x, y), max(0,(p-.5)/.5)*.97)
            else:
                # SECONDS: Effect 6 Crystal Shatter - old digit cracks like glass,
                # shards fly out spinning, then shards converge forming new digit.
                cx, cy2 = x+cell_w/2, y+cell_h/2
                scale = size/150
                rng = np.random.default_rng(6000+ord(old)*131+ord(ch)*17)
                # shard anchors on old & new digit shapes
                a_pts = A["points"][old][::6]   # ~72 shards
                b_pts = A["points"][ch][::6]
                n = min(len(a_pts), len(b_pts)); a_pts, b_pts = a_pts[:n], b_pts[:n]
                cen = np.array([cell_w/2, cell_h/2], np.float32)
                dirs = a_pts-cen; dn = np.hypot(dirs[:,0], dirs[:,1])+1e-6
                dirs = dirs/dn[:,None]
                fly = rng.uniform(.25,.75,n)*cell_h*.24
                spin = rng.uniform(-3.2,3.2,n)
                shard_r = rng.uniform(3.5,8,n)*scale
                cols = [(190,240,255),(255,255,255),(140,220,255),(255,225,170),(210,190,255)]
                # phase 1 (p<.38): old digit cracks, then breaks apart
                if p < .38:
                    _paste_alpha(im, A["sprites"][old], (x, y), 1-p*.55)
                    # crack lines radiating from centre + branching
                    crng = np.random.default_rng(777+ord(old))
                    crack_p = min(p/.22,1)
                    for k in range(11):
                        ang = k/11*2*math.pi + crng.uniform(-.18,.18)
                        L = cell_h*.46*crack_p*crng.uniform(.65,1.05)
                        ex, ey = cx+math.cos(ang)*L*.62, cy2+math.sin(ang)*L
                        mx, my = cx+math.cos(ang)*L*.3+crng.uniform(-9,9), cy2+math.sin(ang)*L*.5+crng.uniform(-9,9)
                        d.line([cx,cy2,mx,my,ex,ey], fill=(235,250,255,int(230*crack_p)), width=max(1,int(2*scale)))
                        bang = ang+crng.uniform(-.7,.7); bl = L*.32
                        d.line([mx,my,mx+math.cos(bang)*bl*.62,my+math.sin(bang)*bl],
                               fill=(200,240,255,int(190*crack_p)), width=max(1,int(1.5*scale)))
                    # impact flash at centre
                    fr = (6+26*crack_p)*scale
                    d.ellipse([cx-fr,cy2-fr,cx+fr,cy2+fr], fill=(255,255,255,int(90*(1-crack_p)+30)))
                # shards: fly out (p .18-.55), hover spin, converge to new digit (.5-1)
                out_e = min(max((p-.16)/.39,0),1); out_e = 1-(1-out_e)**2
                in_e = min(max((p-.48)/.52,0),1); in_e = in_e*in_e*(3-2*in_e)
                scattered = a_pts + dirs*fly[:,None] + np.stack([np.zeros(n), fly*.35],1)  # slight gravity
                pos = a_pts*(1-out_e) + scattered*out_e
                pos = pos*(1-in_e) + b_pts*in_e
                _paste_alpha(im, A["glows"][ch], (x, y), in_e*.7)
                for i in range(n):
                    px, py = x+float(pos[i,0]), y+float(pos[i,1])
                    rot = float(spin[i])*(out_e*(1-in_e)*1.6 + p*.4)
                    r = float(shard_r[i])*(0.75+0.45*math.sin(min(p*1.2,1)*math.pi))
                    # triangular glass shard, spinning
                    pts=[]
                    for j in range(3):
                        aa = rot + j*2.094 + i
                        rr = r*(1.0 if j==0 else .62)
                        pts.append((px+math.cos(aa)*rr, py+math.sin(aa)*rr*1.35))
                    al = int(235*min(1,p*3.2)) if p<.85 else int(235*(1-(p-.85)/.15*.75))
                    col = cols[i % len(cols)]
                    d.polygon(pts, fill=col+(int(al*.55),), outline=(255,255,255,al), width=max(1,int(1.6*scale)))
                    # sparkle glint on some shards
                    if i % 4 == 0:
                        gl = r*1.5
                        d.line([px-gl,py,px+gl,py], fill=(255,255,255,int(al*.85)), width=max(1,int(1.6*scale)))
                        d.line([px,py-gl,px,py+gl], fill=(190,240,255,int(al*.85)), width=max(1,int(1.6*scale)))
                # new digit solidifies from shards
                _paste_alpha(im, A["sprites"][ch], (x, y), max(0,(p-.62)/.38)*.97)
        x += w
    return total_w

def _trans(rem):
    """countdown: (cur_total, prev_total, progress) for digit transition"""
    total = int(math.ceil(rem)); elapsed = total - rem
    return total, total+1, min(elapsed/.68, 1.0)

# ---------- particles ----------
class FX:
    COLORS = [(255,200,87),(80,225,255),(255,105,180),(150,255,170),
              (255,120,90),(190,160,255),(255,255,255)]
    def __init__(self): self.rockets=[]; self.sparks=[]; self.confetti=[]; self.rng=random.Random()
    def launch(self, big=False):
        self.rockets.append([self.rng.uniform(90, W-90), H-30,
            self.rng.uniform(-560,-430), self.rng.uniform(110,330),
            self.rng.choice(self.COLORS), big])
    def burst(self, x, y, color, n=90, power=1.0):
        for _ in range(n):
            a = self.rng.uniform(0, 6.283); sp = self.rng.uniform(40, 300) * power
            self.sparks.append([x, y, math.cos(a)*sp, math.sin(a)*sp - 30,
                                0.0, self.rng.uniform(.9, 2.0), color])
    def confetti_rain(self, n=160):
        for _ in range(n):
            self.confetti.append([self.rng.uniform(0,W), self.rng.uniform(-260,-10),
                self.rng.uniform(-26,26), self.rng.uniform(70,170),
                self.rng.uniform(0,6.28), self.rng.choice(self.COLORS)])
    def update(self, dt, rate):
        self._acc = getattr(self, "_acc", 0) + dt * rate
        while self._acc >= 1: self._acc -= 1; self.launch(rate > 2)
        nr = []
        for r in self.rockets:
            r[1] += r[2] * dt
            if r[1] <= r[3]: self.burst(r[0], r[1], r[4], 150 if r[5] else 95, 1.25 if r[5] else 1)
            else: nr.append(r)
        self.rockets = nr
        ns = []
        for s in self.sparks:
            s[4] += dt
            if s[4] < s[5]:
                s[2] *= (1 - 1.15*dt); s[3] = s[3]*(1-1.15*dt) + 190*dt
                s[0] += s[2]*dt; s[1] += s[3]*dt; ns.append(s)
        self.sparks = ns[-2600:]
        nc = []
        for c in self.confetti:
            c[0] += (c[2] + math.sin(c[4] + c[1]*.02)*36)*dt; c[1] += c[3]*dt; c[4] += dt*4
            if c[1] < H + 16: nc.append(c)
        self.confetti = nc
    def draw(self, d):
        for r in self.rockets:
            d.line([r[0], r[1]+16, r[0], r[1]], fill=(255,220,150,220), width=3)
            d.ellipse([r[0]-3, r[1]-3, r[0]+3, r[1]+3], fill=(255,255,230,255))
        for s in self.sparks:
            f = 1 - s[4]/s[5]; a = int(255 * min(1, f*1.6)); r = 2.6*f + .7
            d.ellipse([s[0]-r, s[1]-r, s[0]+r, s[1]+r], fill=s[6]+(a,))
        for c in self.confetti:
            w2 = 5*abs(math.cos(c[4])) + 1
            d.rectangle([c[0]-w2, c[1]-3, c[0]+w2, c[1]+3], fill=c[5]+(235,))

# ---------- phase logic ----------
def phase_of(now):
    """returns dict: mode, remaining_to_midnight s, next event, mini-celebration label"""
    rem = (MIDNIGHT - now).total_seconds()
    nxt = next((e for e in EVENTS if e[0] > now), None)
    mini = None
    for t, label, big in EVENTS:
        dt = (now - t).total_seconds()
        if 0 <= dt < (90 if big else 45): mini = (label, big, dt)
    if rem > 60: mode = "countdown"
    elif rem > 10: mode = "final60"
    elif rem > 0: mode = "final10"
    elif rem > -90: mode = "midnight"
    else: mode = "party"
    return dict(mode=mode, rem=rem, nxt=nxt, mini=mini)

def fmt(s):
    s = max(0, int(math.ceil(s)))
    return f"{s//3600:02d}:{(s%3600)//60:02d}:{s%60:02d}"


def _pill(d, cx, cy, w, h, fill=(10,14,36,165), outline=(255,200,87,110)):
    d.rounded_rectangle([cx-w/2, cy-h/2, cx+w/2, cy+h/2], h/2, fill=fill, outline=outline, width=1)

def render_frame(now, t_anim, fx, preview_label=None):
    ph = phase_of(now); mode, rem = ph["mode"], ph["rem"]
    im = BG.copy(); d = ImageDraw.Draw(im, "RGBA")
    if mode == "countdown":
        rate = 0.22 if rem > 3600 else 0.4 if rem > 900 else 0.8
    elif mode == "final60": rate = 0.4
    elif mode == "final10": rate = 0.15
    elif mode == "midnight": rate = 4.5
    else: rate = 1.1
    if ph["mini"] and mode not in ("midnight",): rate = max(rate, 2.6)
    if 60 < rem <= 600: rate = max(rate, 1.4)
    fx.update(1/FPS, rate)
    if now.second == 0 and int(t_anim*FPS) % FPS == 0 and mode == "countdown":
        fx.launch(big=True)
    if mode == "midnight" and int(t_anim*FPS) % 36 == 0: fx.confetti_rain(70)
    if mode == "party" and int(t_anim*FPS) % 240 == 0: fx.confetti_rain(50)
    fx.draw(d)
    # top bar: LIVE pill left, Dhaka clock pill right (small, clean)
    pulse = 170 + int(85 * (0.5 + 0.5*math.sin(t_anim*4)))
    _pill(d, 92, 42, 128, 40, outline=(255,90,100,170))
    d.ellipse([48, 35, 62, 49], fill=(255,45,70,pulse))
    paste_center(im, text_img("LIVE", font("bold",24), WHITE), 102, 42)
    _pill(d, W-162, 42, 284, 40, outline=(80,225,255,90))
    paste_center(im, text_img(now.strftime("DHAKA  %I:%M:%S %p"), font("bold",20), (190,230,255)), W-162, 42)
    # elegant title
    if mode == "party":
        paste_center(im, text_img("2027 IS HERE", font("anton",64), GOLD, (255,140,0)), W/2, 104)
    elif mode == "midnight":
        g, gf = GREETINGS[int(-rem // 6) % len(GREETINGS)]
        paste_center(im, text_img(g, font(gf or "anton", 76 if not gf else 62), GOLD, (255,140,0)), W/2, 112)
    else:
        paste_center(im, text_img("NEW YEAR 2027", font("anton",58), GOLD, (255,140,0)), W/2, 96)
        d.line([W/2-150, 132, W/2-24, 132], fill=GOLD+(170,), width=2)
        d.ellipse([W/2-5,128,W/2+5,138], fill=CYAN+(255,))
        d.line([W/2+24, 132, W/2+150, 132], fill=GOLD+(170,), width=2)
        paste_center(im, text_img("C O U N T D O W N   L I V E", font("bold",21), (170,225,255)), W/2, 156)
    d = ImageDraw.Draw(im, "RGBA")
    if mode == "final10":
        n, prev_n, p = _trans(rem)
        d.ellipse([W/2-205, 200, W/2+205, 610], outline=GOLD+(160,), width=3)
        draw_mixed_timer(im, str(n), str(prev_n), p, 405, t_anim, size=320, cell_w=210, colon_w=60, cell_h=390)
        paste_center(im, text_img("GET READY", font("bold",26), (255,190,215)), W/2, 652)
    elif mode == "final60":
        n, prev_n, p = _trans(rem)
        draw_mixed_timer(im, str(n), str(prev_n), p, 380, t_anim, size=290, cell_w=190, colon_w=60, cell_h=360)
        paste_center(im, text_img("SECONDS TO 2027  •  BANGLADESH", font("bold",24), (255,225,170)), W/2, 578)
    elif mode == "midnight":
        paste_center(im, text_img("BANGLADESH WELCOMES 2027", font("bold",32), WHITE), W/2, 292)
        _tot = int(math.ceil(-rem)); _p = min((_tot+rem)/.68, 1.0)
        draw_mixed_timer(im, fmt(-rem), fmt(max(_tot-1,0)), _p, 372, t_anim, size=76, cell_w=50, colon_w=24, cell_h=96)
        paste_center(im, text_img("INTO THE NEW YEAR", font("bold",22), (170,225,255)), W/2, 442)
    else:
        # clean glass panel, big timer
        d.rounded_rectangle([W/2-420, 196, W/2+420, 428], 28, fill=(8,12,34,168), outline=(255,200,87,120), width=1)
        d.line([W/2-380, 197, W/2+380, 197], fill=(255,255,255,36), width=1)
        if mode == "party":
            el = -rem; _tot = int(math.ceil(el)); _p = min((_tot-el)/.68, 1.0)
            draw_mixed_timer(im, fmt(el), fmt(max(_tot-1,0)), _p, 300, t_anim, size=158, cell_w=102, colon_w=46, cell_h=196)
        else:
            _tot, _prev, _p = _trans(rem)
            draw_mixed_timer(im, fmt(rem), fmt(_prev), _p, 300, t_anim, size=158, cell_w=102, colon_w=46, cell_h=196)
        for cx, lab in [(W/2-250,"H O U R S"), (W/2,"M I N U T E S"), (W/2+250,"S E C O N D S")]:
            paste_center(im, text_img(lab, font("bold",20), (255,220,160)), cx, 402)
    # NEXT celebration pill / mini banner
    if mode not in ("final10","final60"):
        if ph["mini"] and mode != "midnight":
            label, big, dt = ph["mini"]
            a = min(1, dt/1.2, max(0, (45-dt)/3))
            txt = f"HAPPY NEW YEAR, {label}"
            _pill(d, W/2, 468, max(620, text_img(txt, font("bold",27), WHITE).width+70), 48, fill=(40,12,44,180), outline=(255,140,200,150))
            paste_center(im, text_img(txt, font("bold",27), (255,205,230)), W/2, 468, alpha=a)
        elif ph["nxt"]:
            t_ev, label, _ = ph["nxt"]
            txt = f"NEXT  •  {label}   {fmt((t_ev-now).total_seconds())}"
            _pill(d, W/2, 468, max(640, text_img(txt, font("bold",26), WHITE).width+70), 48, outline=(80,225,255,110))
            paste_center(im, text_img(txt, font("bold",26), (190,235,255)), W/2, 468)
        else:
            _pill(d, W/2, 468, 560, 48, outline=(80,225,255,110))
            paste_center(im, text_img("THE WHOLE WORLD IS IN 2027", font("bold",25), (190,235,255)), W/2, 468)
        # clean prompt card
        if 60 < rem <= 600:
            prompt_text = f"ONLY {int(math.ceil(rem/60))} MIN TO THE MIDNIGHT SURPRISE"
            fade = 1
        else:
            prompt_text = PROMPTS[int(t_anim // 20) % len(PROMPTS)]
            fade = min(1, (t_anim % 20)/0.6, (20 - t_anim % 20)/0.6)
        d.rounded_rectangle([W/2-430, 516, W/2+430, 574], 18, fill=(10,14,38,158), outline=(255,255,255,42), width=1)
        paste_center(im, text_img(prompt_text, font("bold",28), WHITE), W/2, 545, alpha=max(.2, fade))
    if rem > 0: prog = max(0.0, 1 - rem / 5400)
    else: prog = min(1, -rem / 3780)
    if mode in ("final10","final60"):
        if preview_label: paste_center(im, text_img(preview_label, font("bold",20), (255,255,160)), W/2, H-16)
        return im.convert("RGB")
    # thin elegant progress
    d.rounded_rectangle([120, 607, W-120, 610], 2, fill=(255,255,255,30))
    d.rounded_rectangle([120, 607, 120 + (W-240)*max(0,min(1,prog)), 610], 2, fill=GOLD+(255,))
    # clean ticker
    tick = "HAPPY NEW YEAR 2027   •   LIVE FROM BANGLADESH   •   WHERE ARE YOU WATCHING FROM?   •   TYPE YOUR COUNTRY   •   "
    tim = text_img(tick, font("bold",22), (175,195,230), pad=4)
    off = int(t_anim * 70) % tim.width
    d.rectangle([0, 640, W, 682], fill=(5,7,20,205))
    d.line([0,640,W,640], fill=(255,200,87,70), width=1)
    im.alpha_composite(tim, (-off, 646)); im.alpha_composite(tim, (tim.width-off, 646))
    if preview_label: paste_center(im, text_img(preview_label, font("bold",20), (255,255,160)), W/2, H-14)
    return im.convert("RGB")

# ---------- audio synthesis (original, generated) ----------
SR = 48000
def note(freq, dur, vol=0.2, kind="sine"):
    t = np.arange(int(SR*dur)) / SR
    env = np.exp(-t * 3.2) * np.minimum(1, t*80)
    w = np.sin(2*np.pi*freq*t) + .35*np.sin(4*np.pi*freq*t) + .12*np.sin(6*np.pi*freq*t)
    return (w * env * vol).astype(np.float64)
def make_loop(bpm, energy):
    # C - G - Am - F, 2 bars each; arpeggio + bass + soft kick/hat. Original.
    chords = [(261.63,329.63,392.0,523.25),(196.0,246.94,293.66,392.0),
              (220.0,261.63,329.63,440.0),(174.61,220.0,261.63,349.23)]
    roots = [130.81, 98.0, 110.0, 87.31]
    beat = 60.0/bpm; total = beat*32
    out = np.zeros(int(SR*total))
    rng = np.random.default_rng(3)
    for bar in range(8):
        ch = chords[bar % 4]; root = roots[bar % 4]; t0 = bar*4*beat
        for b in range(4):
            tb = t0 + b*beat
            # bass on 1 & 3, kick each beat (energy-scaled), hat offbeat
            if b % 2 == 0:
                s = note(root, beat*1.8, .30); i = int(tb*SR)
                out[i:i+len(s)] += s[:len(out)-i]
            kt = np.arange(int(SR*.16))/SR
            kick = np.sin(2*np.pi*(120*np.exp(-kt*22)+45)*kt)*np.exp(-kt*16)*.5*energy
            i = int(tb*SR); out[i:i+len(kick)] += kick[:len(out)-i]
            ht = rng.standard_normal(int(SR*.05)); ht = np.diff(np.r_[0, ht])
            hat = ht*np.exp(-np.arange(len(ht))/SR*90)*.10*energy
            i = int((tb+beat/2)*SR); out[i:i+len(hat)] += hat[:max(0,len(out)-i)]
            # arpeggio 8ths
            for e in range(2):
                f = ch[(b*2+e + bar) % 4] * (2 if energy > .8 and e else 1)
                s = note(f, beat*.95, .13 + .05*energy)
                i = int((tb + e*beat/2)*SR); out[i:i+len(s)] += s[:len(out)-i]
        # pad chord
        for f in ch[:3]:
            t = np.arange(int(SR*4*beat))/SR
            pad = np.sin(2*np.pi*f*t)*np.minimum(1,t*2)*np.minimum(1,(4*beat-t)*2)*.045
            i = int(t0*SR); out[i:i+len(pad)] += pad[:len(out)-i]
    out /= max(1e-9, np.max(np.abs(out))) ; out *= .82
    # crossfade loop ends
    n = int(SR*.05); fade = np.linspace(0,1,n)
    out[:n] = out[:n]*fade + out[-n:]*(1-fade)
    return out
def boom(big=True):
    dur = 7.0 if big else 3.5; t = np.arange(int(SR*dur))/SR
    rng = np.random.default_rng(9)
    noise = rng.standard_normal(len(t)); noise = np.convolve(noise, np.ones(24)/24, "same")
    out = noise*np.exp(-t*1.4)*(.85 if big else .5)
    out += np.sin(2*np.pi*(90*np.exp(-t*2.5)+38)*t)*np.exp(-t*1.1)*.9
    if big:  # fanfare C E G C
        for i, f in enumerate([523.25, 659.25, 783.99, 1046.5, 783.99, 1046.5]):
            s = note(f, 1.6, .30); j = int((0.15+i*.32)*SR)
            out[j:j+len(s)] += s[:len(out)-j]
    else:
        for i, f in enumerate([659.25, 783.99, 1046.5]):
            s = note(f, 1.0, .22); j = int((0.1+i*.22)*SR)
            out[j:j+len(s)] += s[:len(out)-j]
    return np.clip(out, -1, 1)
def beep(freq, dur=.22, vol=.35):
    t = np.arange(int(SR*dur))/SR
    return np.sin(2*np.pi*freq*t)*np.minimum(1,t*60)*np.exp(-t*6)*vol
_BELLS = {}
def bell(freq, vol=.10):
    """Soft bell/piano chime (Premium demo sound), cached per freq/vol."""
    key = (round(freq), vol)
    if key not in _BELLS:
        dur = 1.9; t = np.arange(int(SR*dur))/SR
        env = np.exp(-t*2.6)*(1-np.exp(-t*90))
        tone = (np.sin(2*np.pi*freq*t)*.62 + np.sin(4*np.pi*freq*t)*.22*np.exp(-t*4)
                + np.sin(2*np.pi*freq*3.01*t)*.08*np.exp(-t*7)
                + np.sin(np.pi*freq*t)*.16*np.exp(-t*2))
        out = tone*env*vol
        for delay, gain in [(.23,.20),(.41,.12),(.67,.07)]:  # gentle echo
            dd = int(SR*delay); out[dd:] += out[:-dd].copy()*gain
        _BELLS[key] = out
    return _BELLS[key]

LOOPS = {}
def get_loop(name):
    if name not in LOOPS:
        LOOPS[name] = {"calm": lambda: make_loop(100,.45),
                       "build": lambda: make_loop(116,.75),
                       "party": lambda: make_loop(128,1.0)}[name]()
    return LOOPS[name]

SONGS = {}
def load_song(name):
    if name in SONGS: return SONGS[name]
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "music", name + ".mp3")
    data = None
    if os.path.exists(path):
        try:
            raw = subprocess.check_output(
                ["ffmpeg","-v","error","-i",path,"-f","s16le","-ar",str(SR),"-ac","1","pipe:1"])
            data = np.frombuffer(raw, dtype=np.int16).astype(np.float64) / 32768.0
            if len(data) < SR: data = None
        except Exception:
            data = None
    SONGS[name] = data
    return data

class AudioEngine:
    """Song playlist (music/song1-4.mp3) + event overlays; synth loop fallback."""
    PLAYLISTS = {"calm": ["song3","song1"], "build": ["song1","song4"],
                 "party": ["song2","song4","song1"]}
    def __init__(self, clock):
        self.clock = clock; self.pos = {"calm":0,"build":0,"party":0}
        self.fired = set(); self.overlay = None; self.ov_pos = 0
        self.last_tick_sec = None; self.chimes = []
        self.track = None; self.track_pos = 0; self.pl_name = None; self.pl_idx = 0
        for s in ("song1","song2","song3","song4"): load_song(s)
    def _song_chunk(self, name, n):
        pl = [s for s in self.PLAYLISTS[name] if load_song(s) is not None]
        if not pl: return None
        if self.pl_name != name:
            # phase change: jump to first track of new playlist (song2 at midnight)
            self.pl_name = name; self.pl_idx = 0
            self.track = pl[0]; self.track_pos = 0
        out = np.zeros(n); filled = 0
        while filled < n:
            data = load_song(self.track)
            take = min(n - filled, len(data) - self.track_pos)
            out[filled:filled+take] = data[self.track_pos:self.track_pos+take]
            filled += take; self.track_pos += take
            if self.track_pos >= len(data):
                self.pl_idx = (self.pl_idx + 1) % len(pl)
                self.track = pl[self.pl_idx]; self.track_pos = 0
        return out * 0.9
    def chunk(self, n=4800):
        now = self.clock(); ph = phase_of(now); rem = ph["rem"]
        if mode_party(rem): name = "party"
        elif rem < 900: name = "build"
        else: name = "calm"
        out = self._song_chunk(name, n)
        if out is None:
            loop = get_loop(name); p = self.pos[name]
            idx = (p + np.arange(n)) % len(loop); out = loop[idx].copy()
            self.pos[name] = p + n
        # event booms
        for t_ev, label, big in EVENTS:
            key = label
            if now >= t_ev and key not in self.fired and (now-t_ev).total_seconds() < 3:
                self.fired.add(key); self.overlay = boom(big); self.ov_pos = 0
        if self.overlay is not None:
            seg = self.overlay[self.ov_pos:self.ov_pos+n]
            out[:len(seg)] += seg; self.ov_pos += n
            if self.ov_pos >= len(self.overlay): self.overlay = None
        # soft bell chime every second, low under the music;
        # rising + a little stronger in the final 10 seconds
        sec = int(math.ceil(rem)) if rem > 0 else int(math.ceil(-rem))
        if sec != self.last_tick_sec and not (0 < rem < 0.45):
            self.last_tick_sec = sec
            if 0 < rem <= 10.2:
                self.chimes.append([bell(660 + (10-sec)*62, .20), 0])
            elif 10.2 < rem <= 60:
                self.chimes.append([bell(1046.5, .13), 0])
            else:
                notes = [523.25, 587.33, 659.25, 783.99, 880.0, 1046.5]
                idx = (-sec if rem > 0 else sec) % len(notes)
                self.chimes.append([bell(notes[idx], .085), 0])
        live_chimes = []
        for samples, pos in self.chimes:
            seg = samples[pos:pos+n]; out[:len(seg)] += seg
            if pos + n < len(samples): live_chimes.append([samples, pos+n])
        self.chimes = live_chimes
        if 0 < rem < 0.45: out[:] *= 0.04   # held breath before boom
        out = np.clip(out, -1, 1)
        stereo = np.repeat((out*32767).astype(np.int16)[:, None], 2, axis=1)
        return stereo.tobytes()
def mode_party(rem): return rem <= 0

# ---------- clocks ----------
def preview_clock_factory():
    # compressed: (real_start, virtual_start, duration)
    D = lambda h,m,s,day=31: datetime(2026,12,day,h,m,s,tzinfo=DHAKA) if day==31 \
        else datetime(2027,1,1,h,m,s,tzinfo=DHAKA)
    segs = [(0,  D(21,57,0), 5, "PREVIEW 1/6 COUNTDOWN + NEXT EVENT"),
            (5,  D(21,59,56), 5, "PREVIEW 2/6 MINI-MIDNIGHT CHINA 22:00"),
            (10, D(23,59,4), 5, "PREVIEW 3/6 FINAL 60"),
            (15, D(23,59,54), 7, "PREVIEW 4/6 FINAL 10 -> MIDNIGHT"),
            (22, D(0,0,2,1), 5, "PREVIEW 5/6 HAPPY NEW YEAR 2027"),
            (27, D(0,29,56,1), 5, "PREVIEW 6/6 PARTY + NEXT INDIA")]
    def clock(t):
        for start, vstart, dur, label in segs:
            if t < start + dur: return vstart + timedelta(seconds=t-start), label
        s, v, d, l = segs[-1]; return v + timedelta(seconds=t-s), l
    return clock

def run(mode, out_path=None, seconds=32):
    fx = FX()
    if mode == "preview":
        clockf = preview_clock_factory(); t0 = time.monotonic()
        clock = lambda: clockf(time.monotonic()-t0)[0]
        label = lambda: clockf(time.monotonic()-t0)[1]
        total_frames = int(seconds*FPS)
    else:
        clock = lambda: datetime.now(DHAKA); label = lambda: None
        total_frames = None
    for _n in ('calm','build','party'): get_loop(_n)
    boom(True); boom(False)
    audio = AudioEngine(clock)
    if mode=='preview': t0 = time.monotonic()
    fifo = f"/tmp/ny2027-audio-{os.getpid()}.fifo"
    if os.path.exists(fifo): os.unlink(fifo)
    os.mkfifo(fifo)
    if mode == "preview":
        cmd = ["ffmpeg","-y","-v","error","-f","rawvideo","-pix_fmt","rgb24",
               "-s",f"{W}x{H}","-r",str(FPS),"-i","pipe:0",
               "-f","s16le","-ar",str(SR),"-ac","2","-i",fifo,
               "-c:v","libx264","-preset","veryfast","-crf","19","-pix_fmt","yuv420p",
               "-c:a","aac","-b:a","160k","-t",str(seconds), out_path]
        secret = None
    else:
        key = os.environ.get("STREAM_KEY","").strip()
        if not key:
            print("STREAM_KEY env var not set - not starting.", file=sys.stderr); return 2
        url = "rtmp://a.rtmp.youtube.com/live2/" + key; secret = key
        cmd = ["ffmpeg","-v","warning","-f","rawvideo","-pix_fmt","rgb24",
               "-s",f"{W}x{H}","-r",str(FPS),"-i","pipe:0",
               "-f","s16le","-ar",str(SR),"-ac","2","-i",fifo,
               "-c:v","libx264","-preset","veryfast","-b:v","4500k","-maxrate","4500k",
               "-bufsize","9000k","-pix_fmt","yuv420p","-g","48","-keyint_min","48",
               "-c:a","aac","-b:a","160k","-f","flv", url]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE,
                            stderr=subprocess.PIPE if secret else None)
    def sanitize_err():
        for line in proc.stderr:
            print(line.decode(errors="replace").replace(secret, "***"), end="", file=sys.stderr)
    if secret: threading.Thread(target=sanitize_err, daemon=True).start()
    stop = threading.Event()
    def audio_thread():
        written = 0; a_start = time.monotonic()
        with open(fifo, "wb") as f:
            while not stop.is_set():
                try: f.write(audio.chunk())
                except BrokenPipeError: break
                written += 4800
                ahead = written / SR - (time.monotonic() - a_start)
                if ahead > 0.25: time.sleep(min(ahead - 0.25, 0.5))
    threading.Thread(target=audio_thread, daemon=True).start()
    frame = 0; start = time.monotonic()
    try:
        while True:
            if total_frames and frame >= total_frames: break
            now = clock()
            if mode == "stream" and now >= END:
                print("01:03 Dhaka reached - ending stream."); break
            t_anim = frame / FPS
            img = render_frame(now, t_anim, fx, label() if mode=="preview" else None)
            proc.stdin.write(np.asarray(img).tobytes())
            frame += 1
            # pace realtime
            target = start + frame / FPS
            delay = target - time.monotonic()
            if delay > 0: time.sleep(delay)
    except (BrokenPipeError, KeyboardInterrupt):
        pass
    finally:
        stop.set()
        try: proc.stdin.close()
        except Exception: pass
        try: proc.wait(timeout=20)
        except Exception: proc.kill()
        if os.path.exists(fifo): os.unlink(fifo)
    print(f"done frames={frame} rc={proc.returncode}")
    return proc.returncode or 0

def stills(outdir):
    os.makedirs(outdir, exist_ok=True); fx = FX()
    cases = [("countdown", datetime(2026,12,31,21,57,30,tzinfo=DHAKA)),
             ("mini_china", datetime(2026,12,31,22,0,8,tzinfo=DHAKA)),
             ("final60", datetime(2026,12,31,23,59,25,tzinfo=DHAKA)),
             ("final10", datetime(2026,12,31,23,59,53,tzinfo=DHAKA)),
             ("midnight", datetime(2027,1,1,0,0,10,tzinfo=DHAKA)),
             ("party", datetime(2027,1,1,0,29,50,tzinfo=DHAKA))]
    for name, now in cases:
        for i in range(50):  # warm particles
            img = render_frame(now, i/FPS + 3, fx)
        img.save(os.path.join(outdir, name + ".jpg"), quality=88)
        print(name, "ok")

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["preview","stream","frames"])
    ap.add_argument("--out", default=os.path.expanduser("~/workspace/your_files/newyear2027-countdown-preview.mp4"))
    ap.add_argument("--seconds", type=float, default=32)
    a = ap.parse_args()
    if a.mode == "frames": stills(os.path.expanduser("~/workspace/newyear2027-live/preview_frames"))
    else: sys.exit(run(a.mode, a.out, a.seconds))
