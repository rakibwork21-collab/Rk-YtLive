"""Real live browser gameplay -> YouTube RTMP (private event).
A real Chrome window under Xvfb opens agar.io and actually plays (mouse
steering, rejoin on death). ffmpeg captures that live screen (x11grab)
and streams it. English host lines are spoken with espeak-ng and shown
as an on-screen caption + audience poll overlay. Nothing is pre-recorded.
Stream key comes only from env YT_STREAM_KEY_GAME and is never printed.
"""
import math, os, random, subprocess, sys, threading, time

KEY = os.environ.get("YT_STREAM_KEY_GAME", "").strip()
DURATION = int(os.environ.get("DURATION_MINUTES", "30")) * 60
GAME_URL = os.environ.get("GAME_URL", "https://agar.io")
CAPTION = "/tmp/caption.txt"
LINES = [
 "Welcome everyone! Rakib is live in the arena. Let us grow this blob together!",
 "Chat poll: should we play safe or hunt big blobs? Type SAFE or HUNT in chat!",
 "Nice, we are eating pellets and getting bigger. Watch out for the giants!",
 "That was close! Steering away from danger. Drop a heart in chat for luck!",
 "Poll time: split attack or keep growing? Vote SPLIT or GROW in chat!",
 "Great teamwork everyone. Keep the comments coming, I am reading chat live!",
 "We are climbing the leaderboard. Let us chase those smaller blobs!",
 "Careful near the virus, it can burst us. Smart play wins this game!",
]

def caption_loop(stop):
    i = 0
    while not stop.is_set():
        with open(CAPTION, "w") as f:
            f.write(LINES[i % len(LINES)])
        i += 1
        stop.wait(14)

def make_voice():
    parts = []
    for i, line in enumerate(LINES):
        wav = f"/tmp/voice{i}.wav"
        subprocess.run(["espeak-ng", "-v", "en-us", "-s", "155", "-w", wav, line], check=False)
        if os.path.exists(wav):
            parts.append(wav)
    with open("/tmp/voice_list.txt", "w") as f:
        for p in parts:
            f.write(f"file '{p}'\nfile '/tmp/silence.wav'\n")
    subprocess.run(["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo",
                    "-t", "6", "/tmp/silence.wav"], capture_output=True)
    return bool(parts)

def play(page, stop):
    page.goto(GAME_URL, wait_until="domcontentloaded", timeout=60000)
    page.wait_for_timeout(6000)
    def join():
        for sel in ["#nick", "input[placeholder*='nick' i]", "input[type='text']"]:
            try:
                el = page.locator(sel).first
                if el.is_visible():
                    el.fill("RAKIB"); break
            except Exception:
                pass
        for sel in ["#play-btn", "button:has-text('Play')", "text=Play"]:
            try:
                el = page.locator(sel).first
                if el.is_visible():
                    el.click(); return True
            except Exception:
                pass
        page.keyboard.press("Enter")
        return True
    join()
    t0 = time.time()
    while not stop.is_set():
        t = time.time() - t0
        # Steer the real blob: sweep around centre, varying radius/direction.
        ang = t * 0.55 + math.sin(t * 0.13) * 1.6
        r = 190 + 130 * math.sin(t * 0.21)
        page.mouse.move(640 + r * math.cos(ang), 360 + r * 0.62 * math.sin(ang))
        page.wait_for_timeout(220)
        if int(t) % 20 == 0:  # if eaten, the menu returns -> rejoin for real
            try:
                if page.locator("#play-btn").first.is_visible():
                    join()
            except Exception:
                pass

def main():
    if not KEY:
        print("ERROR: secret YT_STREAM_KEY_GAME is not set. Add the private "
              "event's stream key as that GitHub Actions secret, then re-run.")
        sys.exit(1)
    open(CAPTION, "w").write(LINES[0])
    voice = make_voice()
    xvfb = subprocess.Popen(["Xvfb", ":99", "-screen", "0", "1280x720x24"])
    os.environ["DISPLAY"] = ":99"
    time.sleep(2)
    from playwright.sync_api import sync_playwright
    stop = threading.Event()
    threading.Thread(target=caption_loop, args=(stop,), daemon=True).start()
    font = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
    vf = (f"drawbox=x=0:y=0:w=1280:h=46:color=black@0.55:t=fill,"
          f"drawtext=fontfile={font}:text='RAKIB LIVE - REAL AGAR.IO GAMEPLAY':"
          f"fontcolor=white:fontsize=26:x=18:y=10,"
          f"drawbox=x=0:y=648:w=1280:h=72:color=black@0.65:t=fill,"
          f"drawtext=fontfile={font}:textfile={CAPTION}:reload=1:fontcolor=yellow:"
          f"fontsize=25:x=(w-text_w)/2:y=672")
    cmd = ["ffmpeg", "-y", "-loglevel", "error",
           "-f", "x11grab", "-framerate", "30", "-video_size", "1280x720", "-i", ":99"]
    if voice:
        cmd += ["-stream_loop", "-1", "-f", "concat", "-safe", "0", "-i", "/tmp/voice_list.txt"]
    else:
        cmd += ["-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo"]
    cmd += ["-f", "lavfi", "-i", "aevalsrc=0.05*sin(2*PI*220*t)+0.04*sin(2*PI*330*t):s=44100",
            "-filter_complex", f"[0:v]{vf}[v];[1:a][2:a]amix=inputs=2:duration=first[a]",
            "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-preset", "veryfast",
            "-b:v", "4500k", "-pix_fmt", "yuv420p", "-g", "60", "-c:a", "aac",
            "-b:a", "128k", "-t", str(DURATION), "-f", "flv",
            f"rtmp://a.rtmp.youtube.com/live2/{KEY}"]
    ff = None
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=False, channel="chrome", args=[
                "--no-sandbox", "--disable-dev-shm-usage", "--window-size=1280,720",
                "--window-position=0,0", "--kiosk", "--autoplay-policy=no-user-gesture-required"])
            page = browser.new_page(viewport={"width": 1280, "height": 720})
            threading.Thread(target=lambda: play(page, stop), daemon=True).start()
            time.sleep(10)  # let the real game load before going live
            ff = subprocess.Popen(cmd, stderr=subprocess.PIPE, text=True)
            print("Streaming real gameplay to the private event...", flush=True)
            try:
                ff.wait(timeout=DURATION + 120)
            except subprocess.TimeoutExpired:
                ff.terminate()
            browser.close()
    finally:
        stop.set()
        if ff and ff.poll() is None:
            ff.terminate()
        xvfb.terminate()
    print("Game live finished.")

if __name__ == "__main__":
    main()
