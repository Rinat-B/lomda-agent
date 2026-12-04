"""Drive the desktop UI in Edge against `python -m agent.cli --serve --fake-llm --port 8800` (serving
desktop/ui/dist) and save screenshots to evals/results/desktop/.

--acceptance runs the rc3 acceptance list instead (evals/results/desktop/rc3/, with results.json):
  1. my messages are shown, also my answers at the gates;
  2. a dropped file and a request reach gate 1;
  3. a change request gets an explicit answer, also when nothing changed;
  4. "continue a conversation" and "/resume N" work, and the history is shown;
  5. "create summary" makes a real summary;
  6. the lesson is saved and opens inside the app.

--rc5 runs the rc4 findings 18, 20, 21 and 0 (more / less on a cut card) (evals/results/desktop/rc5/, with results.json):
  18. a fake 429 opens the "free models busy" modal; each of its three buttons answers it (1 tries again,
      2 switches to balanced after its yes, 3 stops), and no CLI text (1/2/3, [Y/N], /resume) is shown;
  20. "continue a conversation" shows the whole conversation: node lines, the gate cards, my messages;
  21. resuming a run stopped inside a node says what runs again and why, and asks [Y/N] with the cost.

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
UI_APPROVED = json.loads((ROOT / "agent" / "assets" / "messages_he.json").read_text(encoding="utf-8"))["desktop"]["you"]["approved"]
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


MESSAGES = json.loads((ROOT / "agent" / "assets" / "messages_he.json").read_text(encoding="utf-8"))
REQUEST = "בנה לי לומדה מהמצגת"
CHANGE_1 = "להוסיף נושא על צמיגים"
CHANGE_2 = "עוד נושא על צמיגים"
QUESTION = "למה בחרת את הנושא הראשון?"


def he(key: str, **kw) -> str:
    node = MESSAGES
    for part in key.split("."):
        node = node[part]
    for k, v in kw.items():
        node = node.replace("{" + k + "}", str(v))
    return node


def my_bubbles(page: Page) -> list[str]:
    return [t.strip() for t in page.locator(".msg.user .bubble").all_inner_texts()]


def drop_file(page: Page, path: Path) -> None:
    """A real drop event with the file's bytes (the same handler as dragging a file from Explorer)."""
    import base64

    data = base64.b64encode(path.read_bytes()).decode()
    page.evaluate("""([name, b64]) => {
        const bytes = Uint8Array.from(atob(b64), c => c.charCodeAt(0));
        const dt = new DataTransfer();
        dt.items.add(new File([bytes], name));
        const app = document.querySelector('.app');
        app.dispatchEvent(new DragEvent('dragenter', {dataTransfer: dt, bubbles: true}));
        app.dispatchEvent(new DragEvent('drop', {dataTransfer: dt, bubbles: true, cancelable: true}));
    }""", [path.name, data])


def send(page: Page, text: str) -> None:
    page.locator(".composer textarea").fill(text)
    page.keyboard.press("Enter")


def new_conversation(page: Page) -> None:
    page.get_by_role("button", name=UI["new"], exact=True).click()
    modal_answer(page, UI["yes"])


def acceptance(url: str) -> int:
    out = OUT / "rc3"
    out.mkdir(parents=True, exist_ok=True)
    titles = MESSAGES["desktop"]["gate"]["titles"]
    results: list[dict] = []

    def check(number: int, name: str, ok: bool, detail: str = "") -> None:
        results.append({"check": number, "name": name, "ok": bool(ok), "detail": detail})
        print("PASS" if ok else "FAIL", number, name, detail.encode("ascii", "replace").decode())

    def snap(page: Page, name: str) -> None:
        page.wait_for_timeout(400)
        page.screenshot(path=str(out / f"{name}.png"))

    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge")
        page = browser.new_page(viewport={"width": 1366, "height": 900}, accept_downloads=True)
        try:
            page.goto(url)
            expect(page.locator(".composer textarea")).to_be_visible(timeout=TIMEOUT)
            new_conversation(page)

            # 2. a dropped file and a request reach gate 1
            drop_file(page, SAMPLE)
            expect(page.locator(".file-list li")).to_have_count(1, timeout=TIMEOUT)
            snap(page, "01_file_dropped")
            send(page, REQUEST)
            wait_card_title(page, titles["type"])
            click_in_card(page, UI["yes"])
            wait_card_title(page, titles["clarify"])
            click_in_card(page, UI["accept_defaults"])
            wait_card_title(page, titles["topics"])
            snap(page, "02_gate1_reached")
            check(2, "dropped file + request reach gate 1", True, SAMPLE.name)

            # 3. a change gets an explicit answer, also when nothing changed
            body = page.locator(".gate-card.active .gate-body")
            click_in_card(page, UI["change"])
            active_card(page).locator("textarea").fill(CHANGE_1)
            click_in_card(page, UI["send_change"])
            added = he("gate.change.added", items="TIRES")
            expect(body).to_contain_text(added, timeout=TIMEOUT)
            snap(page, "03_change_added")
            click_in_card(page, UI["change"])
            active_card(page).locator("textarea").fill(CHANGE_2)
            click_in_card(page, UI["send_change"])
            nothing = he("gate.change.nothing_topics")
            expect(body).to_contain_text(nothing[:40], timeout=TIMEOUT)
            snap(page, "04_change_nothing")
            check(3, "a change says what changed, or that nothing did", True)

            click_in_card(page, UI["ask"])
            active_card(page).locator("textarea").fill(QUESTION)
            click_in_card(page, UI["send_question"])
            expect(page.locator(".gate-card.active .gate-answer")).to_be_visible(timeout=TIMEOUT)

            # 1. my messages, also my answers at the gates
            mine = my_bubbles(page)
            want = [REQUEST, he("desktop.you.approved"), CHANGE_1, CHANGE_2, QUESTION]
            page.locator(".msg.user .bubble").last.scroll_into_view_if_needed()
            snap(page, "05_my_messages")
            check(1, "my messages and gate answers are bubbles", all(w in mine for w in want),
                  f"{len(mine)} bubbles; missing {[w for w in want if w not in mine]}")

            # 4. "continue a conversation" (the list as buttons) and "/resume N", with the history
            new_conversation(page)  # pauses the waiting gate
            page.get_by_role("button", name=UI["resume"], exact=True).click()
            dialog = page.get_by_role("dialog")
            expect(dialog.locator(".resume-list li").first).to_be_visible(timeout=TIMEOUT)
            snap(page, "06_resume_list")
            dialog.locator(".resume-list li").first.get_by_role("button").click()
            wait_card_title(page, titles["topics"])
            expect(page.locator(".msg.user .bubble").first).to_be_visible(timeout=TIMEOUT)
            history = my_bubbles(page)
            snap(page, "07_resumed_with_history")
            ok_button = all(w in " ".join(history) for w in (REQUEST, CHANGE_1, QUESTION))

            new_conversation(page)
            send(page, "/resume")
            expect(page.get_by_role("dialog").locator(".resume-list li").first).to_be_visible(timeout=TIMEOUT)
            snap(page, "08_resume_typed_opens_the_list")
            page.get_by_role("button", name=UI["close"]).click()
            send(page, "/resume 1")
            wait_card_title(page, titles["topics"])
            expect(page.locator(".msg.user .bubble").first).to_be_visible(timeout=TIMEOUT)
            history_n = my_bubbles(page)
            snap(page, "09_resume_n_with_history")
            ok_n = all(w in " ".join(history_n) for w in (REQUEST, CHANGE_1, QUESTION))
            check(4, "continue (buttons) and /resume N, with the history", ok_button and ok_n,
                  f"button: {len(history)} bubbles, /resume 1: {len(history_n)} bubbles")

            # 6. the lesson is saved and opens inside the app
            click_in_card(page, UI["approve"])
            wait_card_title(page, titles["structure"])
            click_in_card(page, UI["approve"])
            modal_answer(page, UI["no"])  # the browser check
            wait_card_title(page, titles["review"])
            click_in_card(page, UI["approve"])
            modal_answer(page, UI["yes"])  # write the files
            saved = page.locator(".bubble.success").last
            expect(saved).to_be_visible(timeout=TIMEOUT)
            expect(page.locator(".status")).to_have_text(UI["status_idle"], timeout=TIMEOUT)
            snap(page, "10_lesson_saved")
            saved.get_by_role("button").click()
            frame = page.get_by_role("dialog").locator("iframe").first
            expect(frame).to_be_visible(timeout=TIMEOUT)
            page.wait_for_timeout(1500)
            snap(page, "11_lesson_open_in_app")
            check(6, "the lesson is saved and opens in the app", True)
            page.get_by_role("button", name=UI["close"]).click()

            # 5. "create summary" makes a real summary
            with page.expect_download() as download:
                page.get_by_role("button", name=UI["summary"], exact=True).click()
            target = out / "summary.txt"
            download.value.save_as(str(target))
            text = target.read_text(encoding="utf-8")
            snap(page, "12_summary_downloaded")
            parts = [he("summary.request_title"), he("summary.topics_title"), he("summary.gates_title"),
                     he("summary.result_title"), he("summary.technical_title"), CHANGE_1]
            missing = [x for x in parts if x not in text]
            check(5, "create summary makes a real summary", not missing, f"{len(missing)} sections missing")
        except Exception as e:  # noqa: BLE001 - record the failure with a screenshot
            snap(page, "99_failure")
            check(0, "run stopped", False, f"{type(e).__name__}: {str(e)[:300]}")
        finally:
            browser.close()
    (out / "results.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0 if len(results) == 8 and all(r["ok"] for r in results) else 1


CLI_ONLY = ("כתבו 1, 2 או 3", "[Y/N]", "/resume", "1 = ", "2 = ")


def rc5(url: str) -> int:
    out = OUT / "rc5"
    out.mkdir(parents=True, exist_ok=True)
    titles = MESSAGES["desktop"]["gate"]["titles"]
    options = UI["busy_options"]
    results: list[dict] = []
    retries: list[str] = []

    def check(number: int, name: str, ok: bool, detail: str = "") -> None:
        results.append({"finding": number, "name": name, "ok": bool(ok), "detail": detail})
        print("PASS" if ok else "FAIL", number, name, detail.encode("ascii", "replace").decode())

    def snap(page: Page, name: str) -> None:
        page.wait_for_timeout(400)
        page.screenshot(path=str(out / f"{name}.png"), full_page=False)

    def chat_text(page: Page) -> str:
        return page.locator(".chat").inner_text() if page.locator(".chat").count() else page.inner_text("body")

    def to_busy_modal(page: Page) -> None:
        """A new lesson whose first model call after the clarify gate gets a fake 429 from every model."""
        new_conversation(page)
        expect(page.locator(".file-list li")).to_have_count(0, timeout=TIMEOUT)  # the new conversation's list
        drop_file(page, SAMPLE)
        try:
            expect(page.locator(".file-list li")).to_have_count(1, timeout=TIMEOUT)
        except AssertionError:  # a known desktop limitation: a read through MCP can time out; the retry works
            retries.append("file read timed out once; dropped again")
            page.keyboard.press("Escape")
            drop_file(page, SAMPLE)
            expect(page.locator(".file-list li")).to_have_count(1, timeout=TIMEOUT * 2)
        expect(page.locator(".status")).to_have_text(UI["status_idle"], timeout=TIMEOUT)
        send(page, REQUEST)
        wait_card_title(page, titles["type"])
        click_in_card(page, UI["yes"])
        wait_card_title(page, titles["clarify"])
        assert page.request.post(f"{url}/api/fake/busy?times=1").ok
        click_in_card(page, UI["accept_defaults"])
        expect(page.get_by_role("dialog")).to_contain_text(titles["busy"], timeout=TIMEOUT)

    def resume_first(page: Page) -> None:
        page.get_by_role("button", name=UI["resume"], exact=True).click()
        dialog = page.get_by_role("dialog")
        expect(dialog.locator(".resume-list li").first).to_be_visible(timeout=TIMEOUT)
        dialog.locator(".resume-list li").first.get_by_role("button").click()

    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge")
        page = browser.new_page(viewport={"width": 1366, "height": 900})
        try:
            page.goto(url)
            expect(page.locator(".composer textarea")).to_be_visible(timeout=TIMEOUT)

            # 18, button 3: stop. The modal closes, the chat says so in desktop words.
            to_busy_modal(page)
            snap(page, "18a_busy_modal")
            modal_answer(page, options["3"])
            expect(page.locator(".status")).to_have_text(UI["status_idle"], timeout=TIMEOUT)
            snap(page, "18b_after_button_3_stopped")
            text = chat_text(page)
            cli = [c for c in CLI_ONLY if c in text]
            check(18, "button 3 closes the modal and stops", he("desktop.ui.busy_stopped")[:30] in text and not cli,
                  f"CLI text shown: {cli}")

            # 21 + 20: continue it. The notice says what runs again and why, [Y/N] with the cost in a modal.
            new_conversation(page)
            resume_first(page)
            dialog = page.get_by_role("dialog")
            expect(dialog).to_contain_text("$", timeout=TIMEOUT)
            notice = he("resume.rerun", node=he("report.nodes.research"), reason=he("resume.reason.busy"))
            expect(page.locator(".chat, body").first).to_contain_text(notice[:25], timeout=TIMEOUT)
            snap(page, "21a_resume_says_why_and_asks_the_cost")
            modal_answer(page, UI["no"])
            expect(page.locator(".status")).to_have_text(UI["status_idle"], timeout=TIMEOUT)
            declined = he("resume.rerun_declined")[:25] in chat_text(page)
            snap(page, "21b_no_keeps_it_stopped")
            new_conversation(page)
            resume_first(page)
            modal_answer(page, UI["yes"])
            wait_card_title(page, titles["topics"])
            snap(page, "21c_yes_runs_research_again_to_gate_1")
            check(21, "resume says what runs again and why, [Y/N] with the cost", declined, "")

            # 20: the resumed chat has the whole conversation, in order (top of the chat)
            nodes = page.locator(".status-line").count()
            cards = page.locator(".gate-card.closed").count()
            mine = my_bubbles(page)
            page.locator(".gate-card.closed").first.scroll_into_view_if_needed()
            snap(page, "20a_resumed_history_cards_and_nodes")
            page.locator(".msg.user .bubble").first.scroll_into_view_if_needed()
            snap(page, "20b_resumed_history_top")
            check(20, "resume shows the whole conversation", nodes > 3 and cards >= 2 and REQUEST in mine,
                  f"{nodes} status lines, {cards} closed cards, {len(mine)} my bubbles")

            # 18, button 1: try again; the run goes on to gate 1
            to_busy_modal(page)
            modal_answer(page, options["1"])
            wait_card_title(page, titles["topics"])
            snap(page, "18c_after_button_1_tried_again")
            ok1 = not [c for c in CLI_ONLY if c in chat_text(page)]

            # 18, button 2: balanced, after its own yes/no
            to_busy_modal(page)
            page.get_by_role("dialog").get_by_role("button", name=options["2"], exact=True).click()
            # the busy modal gives way to its own yes/no right away (the same dialog element, new content)
            expect(page.get_by_role("dialog")).to_contain_text("balanced", timeout=TIMEOUT)
            snap(page, "18d_button_2_asks_before_balanced")
            dialog = page.get_by_role("dialog")
            dialog.get_by_role("button", name=UI["yes"], exact=True).click()
            extra = []
            for _ in range(5):  # any further [Y/N] on the way (shown, answered yes, recorded)
                card = page.locator(".gate-card.active .gate-badge")
                page.wait_for_timeout(1500)
                if card.count() and card.first.inner_text() == titles["topics"]:
                    break
                if dialog.count() and dialog.is_visible():
                    extra.append(" ".join(dialog.inner_text()[:80].split()))
                    snap(page, f"18e_extra_question_{len(extra)}")
                    dialog.get_by_role("button", name=UI["yes"], exact=True).click()
            wait_card_title(page, titles["topics"])
            snap(page, "18e_after_button_2_balanced")
            retries.extend(f"button 2: another question on the way: {x}" for x in extra)
            ok2 = not [c for c in CLI_ONLY if c in chat_text(page)]
            check(18, "buttons 1 and 2 answer the modal and the run goes on", ok1 and ok2, "")
            page.request.post(f"{url}/api/model", data={"profile": "free"})
            # 0: a cut card has "more" / "less", by keyboard; a card that is not cut has no button
            click_in_card(page, UI["approve"])  # the long topic map closes; the short cards stay as they were
            expect(page.locator(".gate-body.clamp.cut").first).to_be_attached(timeout=TIMEOUT)
            cards = page.locator(".gate-card.closed").count()
            cut = page.locator(".gate-body.clamp.cut").count()
            toggles = page.locator(".clamp-toggle")
            toggle = toggles.first
            toggle.scroll_into_view_if_needed()
            toggle.focus()
            page.keyboard.press("Enter")
            opened = toggle.get_attribute("aria-expanded") == "true" and page.locator(".gate-body.clamp.open").count() == 1
            snap(page, "00_more_opens_a_cut_card")
            page.keyboard.press("Space")
            closed_again = toggle.get_attribute("aria-expanded") == "false" and page.locator(".gate-body.clamp.open").count() == 0
            check(0, "a cut card opens and closes with more / less from the keyboard",
                  cut >= 1 and toggles.count() == cut and opened and closed_again,
                  f"{cut} cut of {cards} closed cards, {toggles.count()} buttons, opened={opened}, closed={closed_again}")

            # 1 and 2: the structure gate with two different motifs; words typed with the approve button are read,
            # never a silent approval, and the bubble shows them as typed
            wait_card_title(page, titles["structure"])
            card = page.locator(".gate-card.active")
            motifs = [t.strip() for t in card.locator(".gate-choice .choice").all_inner_texts()]
            snap(page, "01_structure_gate_two_motifs")
            same = "המוטיבים זהים"
            click_in_card(page, UI["change"])
            card.locator("textarea").fill(same)
            click_in_card(page, UI["approve"])
            expect(page.locator(".msg.user .bubble").last).to_have_text(same, timeout=TIMEOUT)
            wait_card_title(page, titles["structure"])  # the change was read: the structure gate asks again
            snap(page, "01_typed_words_with_approve_are_read")
            bubbles = my_bubbles(page)
            check(1, "words typed with approve go to the classifier; the bubble shows them",
                  bubbles[-1] == same and UI_APPROVED not in bubbles[-1:], f"last bubble: {bubbles[-1][:40]}")
            check(2, "two motif candidates that differ", len(motifs) == 2 and len(set(motifs)) == 2,
                  " | ".join(m[:30] for m in motifs))

        except Exception as e:  # noqa: BLE001 - record the failure with a screenshot
            import traceback

            snap(page, "99_failure")
            where = [f"line {f.lineno}" for f in traceback.extract_tb(e.__traceback__) if f.name == "rc5"]
            check(0, "run stopped", False, f"{type(e).__name__} at {', '.join(where)}: {str(e)[:200]}")
        finally:
            browser.close()
    results.append({"finding": "-", "name": "retries", "ok": True, "detail": "; ".join(retries) or "none"})
    (out / "results.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0 if len(results) == 8 and all(r["ok"] for r in results) else 1


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:8800")
    parser.add_argument("--acceptance", action="store_true", help="the rc3 acceptance list (rc3/, results.json)")
    parser.add_argument("--rc5", action="store_true", help="the rc4 findings 18, 20, 21 (rc5/, results.json)")
    args = parser.parse_args()
    if args.rc5:
        raise SystemExit(rc5(args.url))
    if args.acceptance:
        raise SystemExit(acceptance(args.url))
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
