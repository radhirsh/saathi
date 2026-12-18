"""Record the kiosk demo WITH SOUND (real run against the local model, no mocks).

Each traveller question is a recorded clip (tests/audio) played into the kiosk as if spoken
at the mic. Everything after that is live: offline Whisper hears the language, the agents
answer from station data, and the kiosk speaks the reply. Every sound the kiosk plays is
captured and laid on the video where it played. Only the waits are sped up (shown on screen).

Usage: python scripts/record_kiosk.py [--url http://127.0.0.1:8090/kiosk] [--wait-speed 8]
"""
import argparse
import base64
import shutil
import subprocess
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "demo"
W, H = 1920, 1080

SCENES = [
    ("ta_hyderabad.mp3", "Tamil", "A traveller asks in Tamil: “Which platform for the Hyderabad train? I'm late!”"),
    ("hi_lostbag.mp3", "Hindi", "In Hindi: “My bag is lost, where are the police?”"),
    ("te_waiting.mp3", "Telugu", "In Telugu: “Where is the waiting room?”"),
    ("ml_train.mp3", "Malayalam", "In Malayalam: “Which platform for the Thiruvananthapuram train?”"),
]

OVERLAY_JS = """
window.__sounds = [];
window.__onSound = async (blob) => {
  let m = document.getElementById('sync-mark');
  if (!m) { m = document.createElement('div'); m.id = 'sync-mark'; document.documentElement.appendChild(m); }
  Object.assign(m.style, {position:'fixed', left:'0', top:'0', width:'12px', height:'12px', background:'#ff00ff', zIndex: 2147483647});
  m.style.display = 'block'; setTimeout(() => { m.style.display = 'none'; }, 400);
  const b = new Uint8Array(await blob.arrayBuffer()); let s = '';
  for (let i = 0; i < b.length; i += 0x8000) s += String.fromCharCode.apply(null, b.subarray(i, i + 0x8000));
  window.__sounds.push(btoa(s));
};
window.__demo = {
  badge(text, hot) {
    let b = document.getElementById('demo-badge');
    if (!b) { b = document.createElement('div'); b.id = 'demo-badge'; document.body.appendChild(b); }
    b.textContent = text;
    Object.assign(b.style, {position:'fixed', right:'14px', top:'17px', zIndex: 99999, pointerEvents:'none', padding:'8px 14px',
      borderRadius:'999px', font:'600 13px system-ui, sans-serif', color:'#fff',
      background: hot ? 'rgba(217,119,6,.95)' : 'rgba(15,23,42,.85)', boxShadow:'0 4px 18px rgba(0,0,0,.35)'});
  },
  caption(text) {
    let c = document.getElementById('demo-cap');
    if (!c) { c = document.createElement('div'); c.id = 'demo-cap'; document.body.appendChild(c); }
    c.textContent = text; c.style.display = text ? 'block' : 'none';
    Object.assign(c.style, {position:'fixed', left:'1.5vw', bottom:'2.5vh', width:'38vw', zIndex: 99998, pointerEvents:'none',
      padding:'10px 16px', borderRadius:'12px', font:'600 20px/1.35 system-ui, sans-serif', color:'#0f172a',
      background:'#fde68a', boxShadow:'0 6px 24px rgba(0,0,0,.25)'});
  },
};
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:8090/kiosk")
    ap.add_argument("--wait-speed", type=int, default=8)
    ap.add_argument("--model", default="local gemma4:12b · offline Whisper")
    ap.add_argument("--scenes", type=int, default=len(SCENES))
    a = ap.parse_args()

    OUT.mkdir(parents=True, exist_ok=True)
    tmp = OUT / "_raw"
    shutil.rmtree(tmp, ignore_errors=True)
    t0 = time.monotonic()
    clock = lambda: time.monotonic() - t0

    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge", headless=True,
                                    args=["--autoplay-policy=no-user-gesture-required"])
        ctx = browser.new_context(viewport={"width": W, "height": H}, device_scale_factor=1,
                                  record_video_dir=str(tmp), record_video_size={"width": W, "height": H})
        ctx.add_init_script(OVERLAY_JS)
        page = ctx.new_page()
        errs = []
        page.on("pageerror", lambda e: errs.append(str(e)))
        demo = lambda js: page.evaluate(js)
        real = f"● REAL RUN · {a.model}"
        hot = f"⏩ sped up {a.wait_speed}× · model thinking"
        state_is = lambda *s: page.wait_for_function(
            f"{list(s)}.includes(document.body.dataset.state)", timeout=900_000, polling=100)

        page.goto(a.url, wait_until="networkidle")
        page.wait_for_timeout(500)
        demo(f"__demo.badge({real!r}, false)")
        demo("__demo.caption('Saathi kiosk at the station entrance. No reading, no buttons to choose: just press and speak, in any of 12 languages.')")
        page.wait_for_timeout(7000)

        for clip, lang, caption in SCENES[: a.scenes]:
            data = base64.b64encode((ROOT / "tests" / "audio" / clip).read_bytes()).decode()
            demo(f"__demo.caption({caption!r})")
            page.wait_for_timeout(1500)
            page.evaluate("c => { const b = Uint8Array.from(atob(c), x => x.charCodeAt(0));"
                          " saathiKiosk.demoSpeak(new Blob([b], {type: 'audio/mpeg'})); }", data)
            state_is("hearing")
            demo(f"__demo.caption('Whisper, running offline on this laptop, hears which language it is.'); __demo.badge({hot!r}, true)")
            state_is("thinking", "idle")
            demo(f"__demo.badge({real!r}, false)")
            demo(f"__demo.caption('Heard {lang}. She answers at once in {lang}, while the agents look up the station data.')")
            page.wait_for_timeout(4500)
            demo(f"__demo.badge({hot!r}, true)")
            s = clock()
            state_is("answer", "speaking", "idle")
            demo(f"__demo.badge({real!r}, false)")
            print(f"[{clock():6.0f}s] {lang}: answered after {clock() - s:.0f}s", flush=True)
            demo(f"__demo.caption('The answer is spoken aloud in {lang}, with a big sign anyone can read. Every number is checked against station data.')")
            try:
                state_is("speaking")
            except Exception:
                pass
            page.wait_for_function("document.body.dataset.state !== 'speaking'", timeout=120_000, polling=100)
            page.wait_for_timeout(2500)

        demo("__demo.caption('Saathi · 12 Indian languages · runs on a laptop with open models · github.com/radhirsh/saathi')")
        page.wait_for_timeout(5000)
        sounds = page.evaluate("window.__sounds")
        video = page.video.path()
        ctx.close()
        browser.close()
    if errs:
        print("PAGE ERRORS:", errs)

    raw = OUT / "saathi-kiosk-raw.webm"
    shutil.move(video, raw)
    shutil.rmtree(tmp, ignore_errors=True)
    snd = OUT / "_sounds"
    shutil.rmtree(snd, ignore_errors=True)
    snd.mkdir()
    for i, b64 in enumerate(sounds):
        (snd / f"{i:03d}.mp3").write_bytes(base64.b64decode(b64))
    print("sounds captured:", len(sounds))

    mp4 = OUT / "saathi-kiosk.mp4"
    subprocess.run([sys.executable, str(Path(__file__).with_name("edit_demo.py")), str(raw), str(mp4),
                    "--speed", str(a.wait_speed), "--sounds", str(snd)], check=True)
    shutil.rmtree(snd, ignore_errors=True)
    print("demo:", mp4, f"| total {clock():.0f}s")


if __name__ == "__main__":
    main()
