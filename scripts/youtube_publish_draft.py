"""Finish a draft upload: rewrite its title and description and publish it (YouTube Studio, signed-in profile).

Usage: python scripts/youtube_publish_draft.py --profile DIR DRAFT_NAME   (the name the draft row shows)
Prints VIDEO_URL https://youtu.be/<id>
"""
import argparse
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
from youtube_upload import DESCRIPTION, EDGE, THUMB, TITLE  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", required=True)
    ap.add_argument("--debug-dir", default=".")
    ap.add_argument("draft_name")
    a = ap.parse_args()
    dbg = Path(a.debug_dir)
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(
            a.profile, executable_path=EDGE, headless=False, viewport={"width": 1400, "height": 950},
            ignore_default_args=["--enable-automation"], args=["--disable-blink-features=AutomationControlled"])
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        try:
            page.goto("https://studio.youtube.com/")
            page.wait_for_url("**/channel/UC**", timeout=120_000)
            channel = page.url.split("/channel/")[1].split("/")[0]
            page.goto(f"https://studio.youtube.com/channel/{channel}/videos/upload")
            row = page.locator("ytcp-video-row").filter(has_text=a.draft_name).filter(has_text="Edit draft").first
            row.wait_for(timeout=60_000)
            row.get_by_text("Edit draft").first.click()
            dialog = page.locator("ytcp-uploads-dialog")
            title = dialog.locator("#title-textarea #textbox")
            title.wait_for(timeout=30_000)
            title.click(); page.keyboard.press("Control+A"); page.keyboard.type(TITLE)
            desc = dialog.locator("#description-textarea #textbox")
            desc.wait_for(timeout=30_000)
            desc.click(); page.keyboard.press("Control+A"); page.keyboard.press("Delete")
            page.keyboard.type(DESCRIPTION)
            dialog.get_by_text("Playlists", exact=True).first.click()  # close the hashtag suggestions
            page.wait_for_timeout(1500)
            print("title and description set", flush=True)
            try:
                dialog.locator("input[type=file]").first.set_input_files(str(THUMB), timeout=15_000)
                page.wait_for_timeout(4000)
                print("thumbnail set", flush=True)
            except Exception as e:
                print("thumbnail skipped:", type(e).__name__, flush=True)
            dialog.locator('tp-yt-paper-radio-button[name="VIDEO_MADE_FOR_KIDS_NOT_MFK"]').click()
            page.wait_for_timeout(1500)
            for _ in range(3):  # Details -> Video elements -> Checks -> Visibility
                dialog.locator("#next-button").click()
                page.wait_for_timeout(2500)
            dialog.locator('tp-yt-paper-radio-button[name="PUBLIC"]').first.click(timeout=30_000)
            page.wait_for_timeout(1000)
            url = dialog.locator('a[href*="youtu.be/"]').first.get_attribute("href")
            dialog.locator("#done-button").click()  # "Publish"
            page.wait_for_timeout(8000)
            page.screenshot(path=str(dbg / "yt_public.png"))
            print("VIDEO_URL", url, flush=True)
        except Exception as e:
            page.screenshot(path=str(dbg / "yt_error2.png"))
            print("ERROR", type(e).__name__, str(e)[:300], flush=True)
        finally:
            ctx.close()


if __name__ == "__main__":
    main()
