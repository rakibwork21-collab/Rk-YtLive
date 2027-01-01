"""Real agar.io gameplay -> YouTube RTMP. Playwright sync calls stay on
main thread; ffmpeg subprocess while main steers. Key never printed."""
import math, os, random, subprocess, sys, threading, time
KEY=os.environ.get('YT_STREAM_KEY_GAME','').strip()
DURATION=int(os.environ.get('DURATION_MINUTES','30'))*60
GAME_URL=os.environ.get('GAME_URL','https://agar.io')
CAPTION='/tmp/caption.txt'
LINES=["Welcome everyone! Rakib is live in the arena. Let us grow this blob together!","Chat poll: should we play safe or hunt big blobs? Type SAFE or HUNT in chat!","Nice, we are eating pellets and getting bigger. Watch out for the giants!","That was close! Steering away from danger. Drop a heart in chat for luck!","Poll time: split attack or keep growing? Vote SPLIT or GROW in chat!","Great teamwork everyone. Keep the comments coming, I am reading chat live!","We are climbing the leaderboard. Let us chase those smaller blobs!","Careful near the virus, it can burst us. Smart play wins this game!"]
def caption_loop(stop):
    i=0
    while not stop.is_set():
        open(CAPTION,'w').write(LINES[i%len(LINES)]); i+=1; stop.wait(14)
def make_voice():
    parts=[]
    for i,line in enumerate(LINES):
        wav=f'/tmp/voice{i}.wav'
        if subprocess.run(['espeak-ng','-v','en','-s','155','-w',wav,line]).returncode==0 and os.path.exists(wav): parts.append(wav)
    if parts: open('/tmp/voice_list.txt','w').write(''.join(f"file '{p}'\n" for p in parts))
    return bool(parts)
def dismiss(page):
    for sel in ['.fc-cta-consent','#onetrust-accept-btn-handler',"button:text-is('Accept all')","button:text-is('I agree')","button:text-is('Consent')","button:text-is('Accept')"]:
        try:
            loc=page.locator(sel).first
            if loc.is_visible(timeout=500): loc.click(timeout=2000); print('dismissed',sel,flush=True); page.wait_for_timeout(800)
        except Exception: pass
def visible(page,sel):
    try: return page.locator(sel).first.is_visible(timeout=800)
    except Exception: return False
def load_game(page):
    urls=[]
    for u in [GAME_URL,'https://www.agar.io','https://agar.io/#ffa','https://gats.io','https://agar.io']:
        if u not in urls: urls.append(u)
    for url in urls:
        try:
            resp=page.goto(url,wait_until='domcontentloaded',timeout=60000)
            print('goto',url,'status',resp.status if resp else None,'title',page.title(),flush=True)
            page.wait_for_timeout(5000); dismiss(page)
            if visible(page,"input[placeholder*='Nick']") or visible(page,'#nick') or visible(page,'#playButton'):
                print('menu found at',url,flush=True); return True
        except Exception as e: print('goto failed',url,type(e).__name__,str(e)[:160],flush=True)
    print('menu NOT found, last title',page.title(),page.url,flush=True); return False
def join_game(page):
    for attempt in range(6):
        dismiss(page)
        if visible(page,"input[placeholder*='Nick']") or visible(page,'#nick') or visible(page,'#playButton'): break
        print('waiting for menu',attempt,flush=True); page.wait_for_timeout(3000)
    try:
        info=page.evaluate("""()=>Array.from(document.querySelectorAll('input,button')).slice(0,40).map(e=>[e.tagName,e.id,e.placeholder||'',(e.innerText||'').trim().slice(0,30),!!(e.offsetWidth||e.offsetHeight)])""")
        print('controls:',info,flush=True)
    except Exception as e: print('controls log failed',type(e).__name__,flush=True)
    for sel in ['#username',"input[placeholder*='Nick']",'#nick',"input[type='text']"]:
        try:
            if visible(page,sel): page.fill(sel,'Rakib',timeout=4000); print('nick filled via',sel,flush=True); break
        except Exception as e: print('nick try',sel,type(e).__name__,flush=True)
    dismiss(page); clicked=False
    for sel in ["button:text-is('Play')",'#play-btn',"button:has-text('Play')"]:
        try:
            if visible(page,sel): page.locator(sel).first.click(timeout=6000); print('play clicked via',sel,flush=True); clicked=True; break
        except Exception as e: print('play try',sel,type(e).__name__,flush=True)
    if not clicked:
        try: page.keyboard.press('Enter'); print('pressed Enter to join',flush=True)
        except Exception: pass
    page.wait_for_timeout(5000)
    print('page after join:',page.title(),page.url,'menu_still_visible=',visible(page,"button:text-is('Play')"),flush=True)
def start_ffmpeg(voice):
    font='/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'
    vf=("drawbox=x=0:y=0:w=1280:h=64:color=black@0.55:t=fill,"
        f"drawtext=fontfile={font}:text='RAKIB LIVE - REAL AGAR.IO GAMEPLAY':fontcolor=white:fontsize=26:x=18:y=10,"
        "drawbox=x=0:y=648:w=1280:h=72:color=black@0.65:t=fill,"
        f"drawtext=fontfile={font}:textfile={CAPTION}:reload=1:fontcolor=yellow:fontsize=22:x=(w-text_w)/2:y=672")
    cmd=['ffmpeg','-y','-loglevel','error','-f','x11grab','-framerate','30','-video_size','1280x720','-i',':99']
    cmd+=['-stream_loop','-1','-f','concat','-safe','0','-i','/tmp/voice_list.txt'] if voice else ['-f','lavfi','-i','anullsrc=r=44100:cl=stereo']
    cmd+=['-filter_complex',f'[0:v]{vf}[v]','-map','[v]','-map','1:a','-c:v','libx264','-preset','veryfast','-b:v','3500k','-maxrate','3500k','-bufsize','7000k','-pix_fmt','yuv420p','-g','60','-r','30','-c:a','aac','-b:a','128k','-ar','44100','-t',str(DURATION),'-f','flv','rtmp://a.rtmp.youtube.com/live2/'+KEY]
    print('Streaming real gameplay to the private event...',flush=True)
    return subprocess.Popen(cmd)
def main():
    if not KEY: print('Missing YT_STREAM_KEY_GAME secret',flush=True); sys.exit(1)
    subprocess.Popen(['Xvfb',':99','-screen','0','1280x720x24']); os.environ['DISPLAY']=':99'; time.sleep(2)
    voice=make_voice(); stop=threading.Event(); threading.Thread(target=caption_loop,args=(stop,),daemon=True).start()
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        args=['--no-sandbox','--window-size=1280,720','--window-position=0,0','--disable-dev-shm-usage','--autoplay-policy=no-user-gesture-required','--disable-blink-features=AutomationControlled']
        try: browser=pw.chromium.launch(headless=False,channel='chrome',args=args)
        except Exception as e: print('chrome channel failed',type(e).__name__,flush=True); browser=pw.chromium.launch(headless=False,args=args)
        ctx=browser.new_context(viewport={'width':1280,'height':720},user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',locale='en-US',timezone_id='Asia/Dhaka',extra_http_headers={'Accept-Language':'en-US,en;q=0.9'})
        page=ctx.new_page()
        load_game(page); join_game(page)
        ff=start_ffmpeg(voice); end=time.time()+DURATION; t0=time.time(); last=0
        while time.time()<end:
            try:
                if ff.poll() is not None: print('ffmpeg died',ff.poll(),'restarting',flush=True); time.sleep(5); ff=start_ffmpeg(voice)                t=time.time()-t0; ang=t*0.35+math.sin(t*0.13)*1.6
                page.mouse.move(640+math.cos(ang)*420,360+math.sin(ang)*260)
                if random.random()<0.012: page.keyboard.press('Space')
                if time.time()-last>25:
                    last=time.time()
                    if visible(page,"button:text-is('Play')"): print('menu visible again, rejoining',flush=True); join_game(page)
                page.wait_for_timeout(400)
            except Exception as e:
                print('steering error',type(e).__name__,str(e)[:160],flush=True); time.sleep(2)
                try: load_game(page); join_game(page)
                except Exception as e2: print('recovery failed',type(e2).__name__,flush=True); time.sleep(5)
        print('stream loop ended, ffmpeg rc:',ff.poll(),flush=True)
        if ff.poll() is None:
            ff.terminate()
            try: ff.wait(timeout=15)
            except Exception: ff.kill()
        browser.close()
    stop.set()
if __name__=='__main__': main()
