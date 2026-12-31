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
    for _ in range(420):  # stars
        x, y = rng.integers(0, W), int(rng.random() ** 1.6 * 560)
        r = rng.choice([1, 1, 1, 2]); a = int(rng.integers(90, 255))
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
    key = (text, fnt.size, fnt.path, color, glow)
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

def render_frame(now, t_anim, fx, preview_label=None):
    ph = phase_of(now); mode, rem = ph["mode"], ph["rem"]
    im = BG.copy(); d = ImageDraw.Draw(im, "RGBA")
    # fireworks rate by phase / scene energy
    if mode == "countdown":
        rate = 0.45 if rem > 3600 else 0.8 if rem > 900 else 1.4
    elif mode in ("final60",): rate = 0.7
    elif mode == "final10": rate = 0.25
    elif mode == "midnight": rate = 5.0
    else: rate = 1.6
    if ph["mini"] and mode not in ("midnight",): rate = max(rate, 3.2)
    if 60 < rem <= 600: rate = max(rate, 2.2)  # last 10 minutes special
    fx.update(1/FPS, rate)
    # mini firework burst every minute on the minute
    if now.second == 0 and int(t_anim*FPS) % FPS == 0 and mode == "countdown":
        fx.launch(big=True); fx.launch(big=True)
    if mode == "midnight" and int(t_anim*FPS) % 36 == 0: fx.confetti_rain(70)
    if mode == "party" and int(t_anim*FPS) % 240 == 0: fx.confetti_rain(50)
    fx.draw(d)
    # LIVE pill + clock
    pulse = 170 + int(85 * (0.5 + 0.5*math.sin(t_anim*4)))
    d.rounded_rectangle([28, 24, 158, 66], 21, fill=(10,10,28,190), outline=(255,80,90,255), width=2)
    d.ellipse([44, 37, 60, 53], fill=(255,45,70,pulse))
    paste_center(im, text_img("LIVE", font("bold",30), WHITE), 106, 45)
    paste_center(im, text_img(now.strftime("DHAKA  %I:%M:%S %p"), font("bold",25), CYAN), W-215, 45)
    # title
    if mode == "party":
        paste_center(im, text_img("2027 IS HERE!", font("anton",76), GOLD, (255,140,0)), W/2, 108)
    elif mode == "midnight":
        g, gf = GREETINGS[int(-rem // 6) % len(GREETINGS)]
        paste_center(im, text_img(g, font(gf or "anton", 84 if not gf else 68), GOLD, (255,140,0)), W/2, 118)
    else:
        paste_center(im, text_img("NEW YEAR 2027", font("anton",72), GOLD, (255,140,0)), W/2, 100)
        paste_center(im, text_img("C O U N T D O W N   L I V E", font("bold",30), CYAN), W/2, 152)
    d = ImageDraw.Draw(im, "RGBA")
    if mode == "final10":
        n = int(math.ceil(rem)); frac = rem - int(rem)
        scale = 1 + 0.35 * max(0, frac - .55) / .45
        big = text_img(str(n), font("anton", int(330*scale)), WHITE, GOLD)
        d.ellipse([W/2-215, 205, W/2+215, 635], outline=GOLD+(200,), width=6)
        paste_center(im, big, W/2, 420)
        d.rounded_rectangle([W/2-170, 648, W/2+170, 700], 26, fill=(10,8,30,220), outline=PINK+(255,), width=2)
        paste_center(im, text_img("GET READY...", font("bold",34), PINK), W/2, 674)
    elif mode == "final60":
        n = int(math.ceil(rem))
        paste_center(im, text_img(str(n), font("anton",300), WHITE, (255,60,80)), W/2, 385)
        paste_center(im, text_img("SECONDS TO 2027 IN BANGLADESH", font("bold",32), GOLD), W/2, 585)
    elif mode == "midnight":
        paste_center(im, text_img("BANGLADESH WELCOMES 2027", font("bold",40), WHITE, CYAN), W/2, 300)
        paste_center(im, text_img(fmt(-rem) + "  INTO THE NEW YEAR", font("anton",64), CYAN), W/2, 395)
    else:
        # main panel
        py0, py1 = 205, 445
        d.rounded_rectangle([W/2-430, py0, W/2+430, py1], 34, fill=(8,10,30,178),
                            outline=GOLD+(235,), width=3)
        if mode == "party":
            el = -rem
            paste_center(im, text_img("+" + fmt(el), font("anton",138), WHITE, CYAN), W/2, 315)
            paste_center(im, text_img("HOURS        MINUTES        SECONDS  INTO 2027",
                                      font("bold",25), GOLD), W/2, 408)
        else:
            paste_center(im, text_img(fmt(rem), font("anton",150), WHITE, (60,160,255)), W/2, 315)
            paste_center(im, text_img("HOURS          MINUTES          SECONDS",
                                      font("bold",26), GOLD), W/2, 408)
    # mini-midnight banner
    if ph["mini"] and mode not in ("midnight", "final10", "final60"):
        label, big, dt = ph["mini"]
        a = min(1, dt/1.2, max(0, (45-dt)/3))
        paste_center(im, text_img(f"HAPPY NEW YEAR, {label}!", font("anton",46), PINK, (255,0,120)),
                     W/2, 492, alpha=a)
    elif mode not in ("final10", "final60"):
        # next event line
        if ph["nxt"]:
            t_ev, label, _ = ph["nxt"]
            paste_center(im, text_img(f"NEXT MIDNIGHT: {label}  in  {fmt((t_ev-now).total_seconds())}",
                                      font("bold",31), CYAN), W/2, 492)
        else:
            paste_center(im, text_img("THE WHOLE WORLD IS IN 2027 NOW", font("bold",31), CYAN), W/2, 492)
    # rotating prompt (last 10 min: special teaser)
    if mode not in ("final10","final60"):
        if 60 < rem <= 600:
            mins = int(math.ceil(rem/60))
            prompt_text = f"ONLY {mins} MIN TO MIDNIGHT SURPRISE!"
            idx = 0
        else:
            idx = int(t_anim // 20) % len(PROMPTS)
            prompt_text = PROMPTS[idx]
        fade = min(1, (t_anim % 20)/0.6, (20 - t_anim % 20)/0.6)
        d.rounded_rectangle([W/2-470, 528, W/2+470, 588], 30, fill=(30,10,44,185),
                            outline=PINK+(220,), width=2)
        paste_center(im, text_img(prompt_text,
                                  font("bold",33), WHITE), W/2, 558, alpha=max(.15, fade))
    # progress bar to midnight (22:30 start -> 00:00) / party (00:00->01:03)
    if rem > 0: prog = max(0.0, 1 - rem / 5400)
    else: prog = min(1, -rem / 3780)
    if mode in ("final10","final60"):
        if preview_label:
            paste_center(im, text_img(preview_label, font("bold",22), (255,255,120)), W/2, H-16)
        return im.convert("RGB")
    d.rounded_rectangle([90, 618, W-90, 632], 7, fill=(255,255,255,50))
    d.rounded_rectangle([90, 618, 90 + (W-180)*max(0,min(1,prog)), 632], 7, fill=GOLD+(255,))
    # ticker
    tick = ("  •  HAPPY NEW YEAR 2027  •  LIVE FROM BANGLADESH  •  "
            "WHERE ARE YOU WATCHING FROM?  •  TYPE YOUR COUNTRY  •  ")
    tim = text_img(tick, font("bold",27), (200,215,255))
    off = int(t_anim * 90) % tim.width
    d.rectangle([0, 644, W, 694], fill=(5,6,20,225))
    im.alpha_composite(tim, (-off, 652)); im.alpha_composite(tim, (tim.width-off, 652))
    if preview_label:
        paste_center(im, text_img(preview_label, font("bold",22), (255,255,120)), W/2, H-14)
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
        self.last_tick_sec = None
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
        # final-10 rising beeps + brief silence before midnight
        if 0 < rem <= 10.2:
            sec = int(math.ceil(rem))
            if sec != self.last_tick_sec:
                self.last_tick_sec = sec
                b = beep(520 + (10-sec)*70); out[:len(b)] += b[:n]
        elif 10.2 < rem <= 60:
            sec = int(math.ceil(rem))
            if sec != self.last_tick_sec:
                self.last_tick_sec = sec
                b = beep(880, .07, .16); out[:len(b)] += b[:n]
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
