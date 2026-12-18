"""Record the Saathi demo with Playwright (real run against the local model, no mocks).

Typing and reading play at normal speed; only the stretches where the model is
thinking are sped up (shown on screen while it happens). Output: docs/demo/saathi-demo.mp4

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
W, H = 1440, 900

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
    Object.assign(c.style, {position:'fixed', left:'655px', top:'10px', pointerEvents:'none', transform:'translateX(-50%)', zIndex: 99998,
      width:'560px', padding:'6px 14px', borderRadius:'10px', font:'600 14px/1.3 system-ui, sans-serif',
      color:'#0f172a', background:'#fde68a', textAlign:'center', boxShadow:'0 6px 24px rgba(0,0,0,.35)'});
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
    marks = []  # (start, end) seconds of model-wait stretches, video clock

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
        page.wait_for_selector('.lang.on')
        demo("""__demo.card('Saathi', [
          'At a railway station I asked for help in Tamil. The staff member spoke Telugu.',
          'We tried Hindi. That did not work either, and both of us got frustrated.',
          'Saathi sits between the counter and the traveller: each side speaks its own language.'])""")
        intro = clock()
        page.wait_for_timeout(7000)
        demo("__demo.card(null)")
        demo(f"__demo.badge({real!r}, false)")
        page.wait_for_selector('.send[data-side="traveller"]:not([disabled])', timeout=600_000)

        # 1) Tamil traveller -> Telugu staff, with the tone coach
        demo("__demo.caption('Counter Bridge · the traveller speaks Tamil, the staff member reads Telugu')")
        page.wait_for_timeout(2500)
        type_text(page, '.say[data-side="traveller"]', TAMIL_Q)
        page.wait_for_timeout(800)
        page.click('.send[data-side="traveller"]')
        wait_model(lambda: page.wait_for_selector('.send[data-side="staff"]:not([disabled])', timeout=900_000))
        demo("__demo.caption('Staff see it in Telugu, plus a tone tip: the traveller is anxious')")
        page.wait_for_timeout(6000)

        # 2) Telugu staff reply -> Tamil traveller
        demo("__demo.caption('The staff member replies in Telugu')")
        type_text(page, '.say[data-side="staff"]', TELUGU_A)
        page.wait_for_timeout(800)
        page.click('.send[data-side="staff"]')
        wait_model(lambda: page.wait_for_function(
            "document.querySelectorAll('#feedTraveller .msg.theirs:not(.pending)').length>=1", timeout=900_000))
        page.wait_for_selector('.send[data-side="staff"]:not([disabled])', timeout=900_000)
        demo("__demo.caption('…and the traveller hears it in Tamil. Platform 4, 15 minutes, lift by the stairs.')")
        page.wait_for_timeout(6000)

        # 3) Face-to-face
        demo("__demo.caption('Face-to-face: one screen on the counter, the traveller half turned around')")
        page.click('#flipBtn'); page.wait_for_timeout(4000); page.click('#flipBtn')
        page.wait_for_timeout(1000)

        # 4) Ask Saathi: Hindi, answered from station data, numbers checked
        demo("__demo.caption('Ask Saathi · a traveller asks the station directly, in Hindi')")
        page.click('.mode[data-mode="ask"]')
        page.wait_for_selector('.send[data-side="ask"]:not([disabled])', timeout=600_000)
        page.wait_for_timeout(2500)
        page.click('.ex >> nth=2')
        wait_model(lambda: page.wait_for_selector('#askSteps li:has-text("Total")', timeout=900_000))
        demo("__demo.caption('Answer in Hindi from station data. Every number is checked against the facts before it is shown.')")
        page.wait_for_timeout(8000)

        demo("__demo.caption('')")
        demo("""__demo.card('Saathi', [
          '12 Indian languages · translator, tone coach, station tools, verifier',
          'Runs locally on an open-weight model (Gemma 4 via Ollama). No cloud, no cost.',
          'Code: github.com/radhirsh/saathi'])""")
        page.wait_for_timeout(6000)

        video = page.video.path()
        ctx.close()
        browser.close()
    if errs:
        print("PAGE ERRORS:", errs)

    raw = OUT / "saathi-demo-raw.webm"
    shutil.move(video, raw)
    shutil.rmtree(tmp, ignore_errors=True)

    # build segments: normal speed between waits, sped up inside waits
    segs, cur = [], max(0.0, intro - 0.2)  # open on the title card
    for s, e in marks:
        s, e = s + 0.3, e - 0.3  # keep the moment the wait starts/ends at normal speed
        if s > cur:
            segs.append((cur, s, 1))
        segs.append((s, e, a.wait_speed))
        cur = e
    segs.append((cur, None, 1))
    parts, labels = [], []
    for i, (s, e, k) in enumerate(segs):
        end = f":end={e:.2f}" if e is not None else ""
        parts.append(f"[0:v]trim=start={s:.2f}{end},setpts=(PTS-STARTPTS)/{k}[v{i}]")
        labels.append(f"[v{i}]")
    graph = ";".join(parts) + ";" + "".join(labels) + f"concat=n={len(segs)}:v=1:a=0,fps=30,format=yuv420p[out]"

    import imageio_ffmpeg
    ff = imageio_ffmpeg.get_ffmpeg_exe()
    mp4 = OUT / "saathi-demo.mp4"
    subprocess.run([ff, "-y", "-loglevel", "error", "-i", str(raw), "-filter_complex", graph, "-map", "[out]",
                    "-c:v", "libx264", "-crf", "22", "-movflags", "+faststart", "-an", str(mp4)], check=True)
    print("demo:", mp4, f"| raw {clock():.0f}s | waits {[round(e - s) for s, e in marks]}")


if __name__ == "__main__":
    main()
