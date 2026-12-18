"""Upload the Saathi demo MP4 to YouTube through YouTube Studio (visible browser, you sign in).

Usage: python scripts/youtube_upload.py --profile DIR [--visibility PUBLIC|UNLISTED]
Prints the video URL. Screenshots of each step go to --debug-dir if something fails.
"""
import argparse
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
VIDEO = ROOT / "docs" / "demo" / "saathi-kiosk.mp4"
THUMB = ROOT / "docs" / "demo" / "thumbnail.png"
TITLE = "Saathi: a voice help kiosk for Indian railway stations - just speak, in your language (real run)"
DESCRIPTION = """Saathi is a talking help kiosk for the station entrance. The traveller presses one button and speaks. No reading, no typing, no picking a language: Saathi works out the language from the voice, checks the station data, and answers aloud in the same language, with a big sign for the platform.

Four situations in this real run:
1. Tamil: which platform for the Hyderabad train? → platform 4
2. Hindi: I lost my bag, where are the police? → railway police, platform 1, helpline 139
3. Telugu: where is the waiting room? → platform 1
4. Malayalam: which platform for the Thiruvananthapuram train? → platform 3

How it works:
- Listening runs offline on the laptop (Whisper), and detects the language by itself
- Agents look up the station facts, write the answer, and a verifier checks every number against the facts before it is spoken
- The answer is spoken with a natural female voice (Microsoft neural voices; only the reply text is sent to be voiced)
- The language model (Gemma 4 via Ollama) runs locally on a laptop CPU

Honest notes: the traveller questions are recorded sample voices played into the kiosk; everything after that is a real run. The model's thinking time is sped up 8x and the video says so on screen. Station data is made up, not live railway information.

Code: https://github.com/radhirsh/saathi
#ai #agents #india #voice #multilingual #accessibility"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", required=True)
    ap.add_argument("--visibility", default="PUBLIC", choices=["PUBLIC", "UNLISTED"])
    ap.add_argument("--debug-dir", default=".")
    args = ap.parse_args()
    dbg = Path(args.debug_dir)

    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(
            args.profile, executable_path=EDGE, headless=False, viewport={"width": 1400, "height": 950},
            ignore_default_args=["--enable-automation"], args=["--disable-blink-features=AutomationControlled"])
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        try:
            page.goto("https://studio.youtube.com/")
            deadline = time.time() + 20 * 60
            last = ""
            while "studio.youtube.com/channel/UC" not in page.url:
                if page.url != last:
                    last = page.url
                    print("waiting on", last.split("?")[0][:90], flush=True)
                if time.time() > deadline:
                    raise SystemExit("Timed out waiting for YouTube sign-in.")
                if "studio.youtube.com" in page.url and "/channel/" not in page.url and "accounts.google" not in page.url:
                    page.wait_for_timeout(4000)
                    if "/channel/" not in page.url:
                        page.goto("https://studio.youtube.com/")  # re-enter Studio after sign-in
                page.wait_for_timeout(2000)
            channel = page.url.split("/channel/")[1].split("/")[0]
            print("signed in, channel", channel, flush=True)

            page.goto(f"https://studio.youtube.com/channel/{channel}/videos/upload?d=ud")
            page.wait_for_selector("input[type=file]", state="attached", timeout=60_000)
            page.set_input_files("input[type=file]", str(VIDEO))
            print("file selected", flush=True)

            title = page.locator("#title-textarea #textbox")
            title.wait_for(timeout=120_000)
            title.click(); page.keyboard.press("Control+A"); page.keyboard.type(TITLE)
            desc = page.locator("#description-textarea #textbox")
            desc.click(); page.keyboard.type(DESCRIPTION)
            page.locator('tp-yt-paper-radio-button[name="VIDEO_MADE_FOR_KIDS_NOT_MFK"]').click()
            print("details filled", flush=True)
            try:  # custom thumbnails need a verified channel; skip quietly if not allowed
                page.locator("#file-loader").first.set_input_files(str(THUMB), timeout=15_000)
                page.wait_for_timeout(4000)
                print("thumbnail set", flush=True)
            except Exception as e:
                print("thumbnail skipped:", type(e).__name__, flush=True)

            for _ in range(3):
                page.locator("#next-button").click()
                page.wait_for_timeout(2500)
            page.locator(f'tp-yt-paper-radio-button[name="{args.visibility}"]').click()
            print("visibility", args.visibility, flush=True)

            link = page.locator('ytcp-uploads-dialog a[href*="youtu.be/"]').first
            link.wait_for(timeout=120_000)
            url = link.get_attribute("href") or link.inner_text()
            # wait for the upload itself to finish before publishing
            done = page.locator("#done-button")
            t0 = time.time()
            while done.get_attribute("aria-disabled") == "true" and time.time() - t0 < 900:
                page.wait_for_timeout(3000)
            done.click()
            page.wait_for_timeout(6000)
            page.screenshot(path=str(dbg / "yt_done.png"))
            print("VIDEO_URL", url, flush=True)
        except Exception as e:
            page.screenshot(path=str(dbg / "yt_error.png"))
            print("ERROR", type(e).__name__, str(e)[:300], flush=True)
            page.wait_for_timeout(5000)
        finally:
            ctx.close()


if __name__ == "__main__":
    main()
