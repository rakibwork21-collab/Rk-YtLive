"""Real live browser gameplay -> YouTube RTMP (private event).
A real Chrome window under Xvfb opens agar.io and actually plays (mouse
steering, rejoin on death). ffmpeg captures that live screen (x11grab)
and streams it. English host lines are spoken with espeak-ng and shown
as an on-screen caption + audience poll overlay. Nothing is pre-recorded.
Stream key comes only from env YT_STREAM_KEY_GAME and is never printed.

FIX: Playwright's sync API is bound to the thread/greenlet that created it.
The old code created the page in the main thread and then used it from a
worker thread, which raised "Cannot switch to a different thread" and left
a blank about:blank page streaming. All Playwright calls now stay on the
main thread; ffmpeg runs as a subprocess while the main thread steers.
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
        r = subprocess.run(["espeak-ng", "-v", "en", "-s", "155", "-w", wav, line])
        if r.returncode == 0 and os.path.exists(wav):
            parts.append(wav)
    if parts:
        with open("/tmp/voice_list.txt", "w") as f:
            for p in parts:
                f.write(f"file '{p}'\n")
    return bool(parts)


def dismiss_popups(page):
    for sel in [
        ".fc-cta-consent",
        "#onetrust-accept-btn-handler",
        "button:has-text('Accept all')",
        "button:has-text('I agree')",
        "button:has-text('Consent')",
        "button:has-text('Accept')",
    ]:
        try:
            loc = page.locator(sel).first
            if loc.is_visible(timeout=600):
                loc.click(timeout=2000)
                print("dismissed popup:", sel, flush=True)
                page.wait_for_timeout(800)
        except Exception:
            pass


def join_game(page):
    dismiss_popups(page)
    try:
        page.fill("#nick", "Rakib", timeout=5000)
    except Exception as e:
        print("nick fill skipped:", type(e).__name__, flush=True)
    dismiss_popups(page)
    try:
        page.click("#play-btn", timeout=8000)
        print("clicked #play-btn", flush=True)
    except Exception as e:
        print("play click failed:", type(e).__name__, str(e)[:200], flush=True)
        try:
            page.keyboard.press("Enter")
        except Exception:
            pass
    page.wait_for_timeout(4000)
    print("page after join:", page.title(), page.url, flush=True)


def start_ffmpeg(voice):
    font = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
    vf = (
        "drawbox=x=0:y=0:w=1280:h=64:color=black@0.55:t=fill,"
        f"drawtext=fontfile={font}:text='RAKIB LIVE - REAL AGAR.IO GAMEPLAY':"
        "fontcolor=white:fontsize=26:x=18:y=10,"
        "drawbox=x=0:y=648:w=1280:h=72:color=black@0.65:t=fill,"
        f"drawtext=fontfile={font}:textfile={CAPTION}:reload=1:fontcolor=yellow:"
        "fontsize=22:x=(w-text_w)/2:y=672"
    )
    cmd = ["ffmpeg", "-y", "-loglevel", "error",
           "-f", "x11grab", "-framerate", "30",
           "-video_size", "1280x720", "-i", ":99"]
    if voice:
        cmd += ["-stream_loop", "-1", "-f", "concat", "-safe", "0",
                "-i", "/tmp/voice_list.txt"]
    else:
        cmd += ["-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo"]
    cmd += ["-filter_complex", f"[0:v]{vf}[v]",
            "-map", "[v]", "-map", "1:a",
            "-c:v", "libx264", "-preset", "veryfast",
            "-b:v", "3500k", "-maxrate", "3500k", "-bufsize", "7000k",
            "-pix_fmt", "yuv420p", "-g", "60", "-r", "30",
            "-c:a", "aac", "-b:a", "128k", "-ar", "44100",
            "-t", str(DURATION), "-f", "flv",
            "rtmp://a.rtmp.youtube.com/live2/" + KEY]
    print("Streaming real gameplay to the private event...", flush=True)
    return subprocess.Popen(cmd)


def main():
    if not KEY:
        print("Missing YT_STREAM_KEY_GAME secret", flush=True)
        sys.exit(1)
    subprocess.Popen(["Xvfb", ":99", "-screen", "0", "1280x720x24"])
    os.environ["DISPLAY"] = ":99"
    time.sleep(2)
    voice = make_voice()
    stop = threading.Event()
    threading.Thread(target=caption_loop, args=(stop,), daemon=True).start()
    from playwright.sync_api import sync_playwright
    ff = None
    with sync_playwright() as pw:
        args = ["--no-sandbox", "--window-size=1280,720",
                "--window-position=0,0", "--disable-dev-shm-usage",
                "--autoplay-policy=no-user-gesture-required"]
        try:
            browser = pw.chromium.launch(headless=False, channel="chrome", args=args)
        except Exception as e:
            print("chrome channel failed, trying bundled:", type(e).__name__, flush=True)
            browser = pw.chromium.launch(headless=False, args=args)
        page = browser.new_page(viewport={"width": 1280, "height": 720})
        for attempt in range(3):
            try:
                page.goto(GAME_URL, wait_until="domcontentloaded", timeout=60000)
                break
            except Exception as e:
                print("goto attempt", attempt, "failed:", type(e).__name__, flush=True)
                page.wait_for_timeout(3000)
        print("loaded:", page.title(), page.url, flush=True)
        page.wait_for_timeout(6000)
        join_game(page)
        ff = start_ffmpeg(voice)
        end = time.time() + DURATION
        t0 = time.time()
        last_check = 0
        while time.time() < end and ff.poll() is None:
            try:
                t = time.time() - t0
                ang = t * 0.35 + math.sin(t * 0.13) * 1.6
                x = 640 + math.cos(ang) * 420
                y = 360 + math.sin(ang) * 260
                page.mouse.move(x, y)
                if random.random() < 0.012:
                    page.keyboard.press("Space")
                if time.time() - last_check > 20:
                    last_check = time.time()
                    try:
                        if page.locator("#play-btn").is_visible(timeout=800):
                            print("menu visible again, rejoining", flush=True)
                            join_game(page)
                    except Exception:
                        pass
                page.wait_for_timeout(400)
            except Exception as e:
                print("steering error:", type(e).__name__, str(e)[:200], flush=True)
                time.sleep(2)
                try:
                    page.goto(GAME_URL, wait_until="domcontentloaded", timeout=60000)
                    page.wait_for_timeout(5000)
                    join_game(page)
                except Exception as e2:
                    print("recovery failed:", type(e2).__name__, flush=True)
                    time.sleep(5)
        print("stream loop ended, ffmpeg rc:", ff.poll(), flush=True)
        if ff.poll() is None:
            ff.terminate()
            try:
                ff.wait(timeout=15)
            except Exception:
                ff.kill()
        browser.close()
    stop.set()


if __name__ == "__main__":
    main()
