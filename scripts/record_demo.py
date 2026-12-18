"""Record the Saathi demo with Playwright (real run against the local model, no mocks).

Typing and reading play at normal speed; only the stretches where the model is
thinking are sped up (shown on screen while it happens). Output: docs/demo/saathi-walkthrough.mp4

Usage: python scripts/record_demo.py [--url http://127.0.0.1:8090/] [--wait-speed 8]
The Saathi server must already be running.
"""
import argparse
import shutil
import subprocess
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "demo"
W, H = 1920, 1080

OVERLAY_JS = """
window.__demo = {
  badge(text, hot) {
    let b = document.getElementById('demo-badge');
    if (!b) { b = document.createElement('div'); b.id = 'demo-badge'; document.body.appendChild(b); }
    b.textContent = text;
    Object.assign(b.style, {position:'fixed', right:'14px', top:'17px', zIndex: 99999, pointerEvents:'none', padding:'8px 14px',
      borderRadius:'999px', font:'600 12px system-ui, sans-serif', color:'#fff',
      background: hot ? 'rgba(217,119,6,.95)' : 'rgba(15,23,42,.85)', boxShadow:'0 4px 18px rgba(0,0,0,.35)'});
  },
  caption(text) {
    let c = document.getElementById('demo-cap');
    if (!c) { c = document.createElement('div'); c.id = 'demo-cap'; document.body.appendChild(c); }
    c.textContent = text; c.style.display = text ? 'block' : 'none';
    const br = document.querySelector('.brand').getBoundingClientRect(), md = document.querySelector('.modes').getBoundingClientRect();
    c.style.left = ((br.right + md.left) / 2) + 'px'; c.style.width = Math.min(820, md.left - br.right - 40) + 'px';
    Object.assign(c.style, {position:'fixed', top:'10px', pointerEvents:'none', transform:'translateX(-50%)', zIndex: 99998,
      padding:'7px 14px', borderRadius:'10px', font:'600 16px/1.3 system-ui, sans-serif',
      color:'#0f172a', background:'#fde68a', textAlign:'center', boxShadow:'0 6px 24px rgba(0,0,0,.35)'});
  },
  spot(sel) {
    document.querySelectorAll('.demo-spot').forEach(e => { e.classList.remove('demo-spot'); });
    if (!document.getElementById('demo-spot-css')) {
      const st = document.createElement('style'); st.id = 'demo-spot-css';
      st.textContent = '.demo-spot{box-shadow:inset 0 0 0 3px #f59e0b,0 0 22px rgba(245,158,11,.6)!important;border-radius:10px;transition:box-shadow .25s}';
      document.head.appendChild(st);
    }
    if (!sel) return;
    document.querySelectorAll(sel).forEach(el => { if (el.offsetParent) el.classList.add('demo-spot'); });
  },
  card(title, lines) {
    let k = document.getElementById('demo-card');
    if (!title) { if (k) k.remove(); return; }
    if (!k) { k = document.createElement('div'); k.id = 'demo-card'; document.body.appendChild(k); }
    k.innerHTML = '<div style="max-width:880px">' +
      '<div style="font:800 46px system-ui,sans-serif;letter-spacing:-.5px;margin-bottom:22px">' + title + '</div>' +
      lines.map(l => '<p style="font:400 22px/1.5 system-ui,sans-serif;margin:10px 0;opacity:.92">' + l + '</p>').join('') +
      '</div>';
    Object.assign(k.style, {position:'fixed', inset:'0', zIndex: 100000, display:'flex', alignItems:'center',
      justifyContent:'center', textAlign:'center', padding:'40px', color:'#fff',
      background:'linear-gradient(135deg,#0f172a 0%,#134e4a 55%,#9a3412 100%)'});
  },
};
"""

TAMIL_Q = "சென்னை எக்ஸ்பிரஸ் எந்த பிளாட்பாரத்தில் வரும்? என் ரயில் தவறிவிடுமோ என்று பயமாக இருக்கிறது."
TELUGU_A = "భయపడకండి. చెన్నై ఎక్స్‌ప్రెస్ 15 నిమిషాల్లో ప్లాట్‌ఫామ్ 4కి వస్తుంది. మెట్ల పక్కన లిఫ్ట్ ఉంది."


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:8090/")
    ap.add_argument("--wait-speed", type=int, default=8)
    ap.add_argument("--model", default="local gemma4:12b")
    a = ap.parse_args()

    def type_text(page, sel, text):
        # insert_text keeps Indic combining characters exact (keyboard.type can turn a sign into a digit key)
        page.click(sel)
        for ch in text:
            page.keyboard.insert_text(ch)
            page.wait_for_timeout(30)
        assert page.input_value(sel) == text, 'typed text does not match'

    OUT.mkdir(parents=True, exist_ok=True)
    tmp = OUT / "_raw"
    shutil.rmtree(tmp, ignore_errors=True)
    marks = []  # (start, end) seconds of model-wait stretches, for the log

    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge", headless=True)
        ctx = browser.new_context(viewport={"width": W, "height": H}, device_scale_factor=1,
                                  record_video_dir=str(tmp), record_video_size={"width": W, "height": H})
        ctx.add_init_script(OVERLAY_JS)
        page = ctx.new_page()
        t0 = time.monotonic()
        clock = lambda: time.monotonic() - t0
        errs = []
        page.on("pageerror", lambda e: errs.append(str(e)))
        demo = lambda js: page.evaluate(js)
        real = f"● REAL RUN · {a.model}"

        def wait_model(fn):
            demo(f"__demo.badge('⏩ sped up {a.wait_speed}× · model thinking', true)")
            s = clock(); fn(); e = clock()
            demo(f"__demo.badge({real!r}, false)")
            marks.append((s, e))
            print(f"[{e:6.0f}s] model wait {e - s:.0f}s", flush=True)

        page.goto(a.url, wait_until="networkidle")
        page.wait_for_selector('.send[data-side="traveller"]:not([disabled])', timeout=600_000)
        demo(f"__demo.badge({real!r}, false)")
        step = lambda text, sel=None: demo(f"__demo.caption({text!r}); __demo.spot({sel!r})")
        page.wait_for_timeout(300)

        # Counter Bridge
        step("Step 1 · Counter Bridge: each person picks their language (traveller Tamil, staff Telugu)", ".langs")
        page.wait_for_timeout(4500)
        step("Step 2 · The traveller speaks (mic) or types a question in Tamil", '.composer:has(.say[data-side="traveller"])')
        page.wait_for_timeout(1500)
        type_text(page, '.say[data-side="traveller"]', TAMIL_Q)
        page.wait_for_timeout(1000)
        page.click('.send[data-side="traveller"]')
        step("Step 3 · Agents at work: the translator, then the tone coach", "#trace")
        wait_model(lambda: page.wait_for_selector('.send[data-side="staff"]:not([disabled])', timeout=900_000))
        step("Step 4 · Staff read it in Telugu, with the original Tamil kept for reference", "#feedStaff .msg")
        page.wait_for_timeout(5000)
        step("Step 5 · Tone coach: the traveller sounds anxious, so staff get one short tip in Telugu", "#coach")
        page.wait_for_timeout(5500)

        step("Step 6 · Staff reply in Telugu", '.composer:has(.say[data-side="staff"])')
        page.wait_for_timeout(1200)
        type_text(page, '.say[data-side="staff"]', TELUGU_A)
        page.wait_for_timeout(1000)
        page.click('.send[data-side="staff"]')
        step("Step 7 · The translator keeps numbers as digits: platform 4, 15 minutes", "#trace")
        wait_model(lambda: page.wait_for_function(
            "document.querySelectorAll('#feedTraveller .msg.theirs:not(.pending)').length>=1", timeout=900_000))
        page.wait_for_selector('.send[data-side="staff"]:not([disabled])', timeout=900_000)
        step("Step 8 · The traveller gets the reply in Tamil (and hears it, where a voice is installed)", "#feedTraveller .msg.theirs")
        page.wait_for_timeout(6000)

        step("Step 9 · Face-to-face: the traveller half flips, so one screen on the counter serves both people", "#sideTraveller")
        page.click('#flipBtn'); page.wait_for_timeout(4500); page.click('#flipBtn')
        page.wait_for_timeout(800)

        # Ask Saathi
        step("Step 10 · Ask Saathi: a traveller asks the station directly", ".mode[data-mode=ask]")
        page.wait_for_timeout(1500)
        page.click('.mode[data-mode="ask"]')
        page.wait_for_selector('.send[data-side="ask"]:not([disabled])', timeout=600_000)
        step("Step 11 · 12 languages; here a Hindi question: “My bag is lost, where are the police?”", "#examples")
        page.wait_for_timeout(3500)
        page.click('.ex >> nth=2')
        step("Step 12 · Understand → look up station data → answer → verify every number", "#askSteps")
        wait_model(lambda: page.wait_for_selector('#askSteps li:has-text("Total")', timeout=900_000))
        step("Step 13 · Answer in Hindi: RPF post on platform 1, helpline 139, checked against station data", "#reply")
        page.wait_for_timeout(6500)
        step("Step 14 · Staff panel: what was understood, which facts were used, the traveller's mood", ".ask-side")
        page.wait_for_timeout(7000)
        demo("__demo.caption(''); __demo.spot(null)")
        page.wait_for_timeout(1500)

        video = page.video.path()
        ctx.close()
        browser.close()
    if errs:
        print("PAGE ERRORS:", errs)

    raw = OUT / "saathi-demo-raw.webm"
    shutil.move(video, raw)
    shutil.rmtree(tmp, ignore_errors=True)

    # cut the final video; the waits are found from the badge in the video itself (see edit_demo.py)
    import sys
    mp4 = OUT / "saathi-walkthrough.mp4"
    subprocess.run([sys.executable, str(Path(__file__).with_name("edit_demo.py")), str(raw), str(mp4),
                    "--speed", str(a.wait_speed)], check=True)
    print("demo:", mp4, f"| raw {clock():.0f}s | waits {[round(e - s) for s, e in marks]}")


if __name__ == "__main__":
    main()
