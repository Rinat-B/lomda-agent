"""Drive the desktop UI in Edge against `python -m agent.cli --serve --fake-llm --port 8800` (serving
desktop/ui/dist) and save screenshots to evals/results/desktop/.

    .venv\\Scripts\\python desktop\\scripts\\screenshots.py [--url http://127.0.0.1:8800]
"""

import argparse
import json
from pathlib import Path

from playwright.sync_api import Page, expect, sync_playwright

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "evals" / "results" / "desktop"
UI = json.loads((ROOT / "agent" / "assets" / "messages_he.json").read_text(encoding="utf-8"))["desktop"]["ui"]
SAMPLE = ROOT / "tests" / "fixtures" / "sample.pptx"
TIMEOUT = 60_000


def shot(page: Page, name: str) -> None:
    page.wait_for_timeout(400)
    page.screenshot(path=str(OUT / f"{name}.png"))
    print("saved", name)


def active_card(page: Page):
    card = page.locator(".gate-card.active")
    expect(card).to_be_visible(timeout=TIMEOUT)
    return card


def click_in_card(page: Page, label: str) -> None:
    active_card(page).get_by_role("button", name=label, exact=True).click()


def wait_card_title(page: Page, title: str) -> None:
    expect(page.locator(".gate-card.active .gate-badge")).to_have_text(title, timeout=TIMEOUT)


def modal_answer(page: Page, label: str) -> None:
    dialog = page.get_by_role("dialog")
    expect(dialog).to_be_visible(timeout=TIMEOUT)
    dialog.get_by_role("button", name=label, exact=True).click()
    expect(dialog).to_be_hidden(timeout=TIMEOUT)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:8800")
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    titles = json.loads((ROOT / "agent" / "assets" / "messages_he.json").read_text(encoding="utf-8"))["desktop"]["gate"]["titles"]

    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge")
        page = browser.new_page(viewport={"width": 1366, "height": 860}, accept_downloads=True)
        page.goto(args.url)
        expect(page.locator(".composer textarea")).to_be_visible(timeout=TIMEOUT)
        page.get_by_role("button", name=UI["new"], exact=True).click()
        modal_answer(page, UI["yes"])
        shot(page, "01_start")

        # drag and drop: the overlay (a real drop is the same upload as the attach button)
        page.evaluate("""() => {
            const dt = new DataTransfer();
            dt.items.add(new File(['x'], 'deck.pptx'));
            document.querySelector('.app').dispatchEvent(new DragEvent('dragenter', {dataTransfer: dt, bubbles: true}));
        }""")
        shot(page, "02_drop_overlay")
        page.evaluate("""() => {
            const dt = new DataTransfer();
            document.querySelector('.app').dispatchEvent(new DragEvent('drop', {dataTransfer: dt, bubbles: true, cancelable: true}));
        }""")

        page.locator("input[type=file]").set_input_files(str(SAMPLE))
        expect(page.locator(".file-list li")).to_have_count(1, timeout=TIMEOUT)
        page.locator(".composer textarea").fill("בנה לי לומדה מהמצגת")
        page.keyboard.press("Enter")

        wait_card_title(page, titles["type"])
        shot(page, "03_type_gate")
        click_in_card(page, UI["yes"])
        wait_card_title(page, titles["clarify"])
        click_in_card(page, UI["accept_defaults"])

        wait_card_title(page, titles["topics"])
        shot(page, "04_topics_gate")
        click_in_card(page, UI["ask"])
        active_card(page).locator("textarea").fill("למה בחרת את הנושא הראשון?")
        shot(page, "05_topics_ask")
        click_in_card(page, UI["send_question"])
        expect(page.locator(".gate-card.active .gate-answer")).to_be_visible(timeout=TIMEOUT)
        shot(page, "06_topics_answer")
        click_in_card(page, UI["change"])
        active_card(page).locator("textarea").fill("להוסיף נושא על צמיגים")
        click_in_card(page, UI["send_change"])
        expect(page.locator(".gate-card.active .gate-body")).to_contain_text("TIRES", timeout=TIMEOUT)
        click_in_card(page, UI["approve"])

        wait_card_title(page, titles["structure"])
        active_card(page).locator("input[type=radio]").nth(1).check()
        shot(page, "07_structure_gate")
        click_in_card(page, UI["back"])
        click_in_card(page, UI["back_to"]["topics"])
        expect(page.get_by_role("dialog")).to_be_visible(timeout=TIMEOUT)
        shot(page, "08_back_confirm")
        modal_answer(page, UI["no"])
        click_in_card(page, UI["approve"])

        expect(page.get_by_role("dialog")).to_be_visible(timeout=TIMEOUT)
        shot(page, "09_hitl_browser_check")
        modal_answer(page, UI["no"])

        wait_card_title(page, titles["review"])
        expect(page.locator(".gate-card.active iframe")).to_be_visible(timeout=TIMEOUT)
        page.wait_for_timeout(1500)
        shot(page, "10_review_gate_preview")
        click_in_card(page, UI["approve"])

        expect(page.get_by_role("dialog")).to_be_visible(timeout=TIMEOUT)
        shot(page, "11_hitl_write_files")
        modal_answer(page, UI["yes"])
        expect(page.locator(".bubble.success").last).to_be_visible(timeout=TIMEOUT)
        expect(page.locator(".status")).to_have_text(UI["status_idle"], timeout=TIMEOUT)
        page.locator(".cost-detail").first.locator("summary").click()
        shot(page, "12_saved_and_cost")
        page.locator(".bubble.success").last.get_by_role("button").click()
        page.wait_for_timeout(1500)
        shot(page, "13_lesson_preview")
        page.get_by_role("button", name=UI["close"]).click()

        with page.expect_download() as download:
            page.get_by_role("button", name=UI["summary"], exact=True).click()
        download.value.save_as(str(OUT / "summary_download.txt"))
        shot(page, "14_summary_downloaded")

        page.get_by_role("button", name=UI["help"], exact=True).click()
        shot(page, "15_help")
        page.get_by_role("button", name=UI["close"]).click()

        page.get_by_role("button", name=UI["settings"], exact=True).click()
        page.get_by_role("dialog").locator("input[type=password]").fill("bad key with spaces")
        page.get_by_role("dialog").get_by_role("button", name=UI["save"], exact=True).click()
        expect(page.locator(".error-text")).to_be_visible(timeout=TIMEOUT)
        shot(page, "16_settings_error")
        page.get_by_role("button", name=UI["close"]).click()

        page.get_by_role("button", name=next(p for p in ["balanced"]), exact=True).click()
        shot(page, "17_profile_confirm")
        modal_answer(page, UI["no"])

        page.get_by_role("button", name=UI["resume"], exact=True).click()
        shot(page, "18_resume")
        page.get_by_role("button", name=UI["close"]).click()

        page.set_viewport_size({"width": 800, "height": 860})
        shot(page, "19_narrow_window")
        browser.close()


if __name__ == "__main__":
    main()
