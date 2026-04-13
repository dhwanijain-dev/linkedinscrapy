import os
import random
import socket
import subprocess
import time
from pathlib import Path

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.options import Options


POST_URL = "https://www.linkedin.com/posts/yashasvisgupta_hiring-startups-growth-activity-7447509694295961600-F-Li?utm_source=social_share_send&utm_medium=member_desktop_web&rcm=ACoAAEkqXG0Bp_Jjgva-q-5MVfYsel64D1KEVw0"
OUTPUT_FILE = Path("all_visible_comments_raw.txt")

BRAVE_BINARY_PATH = (
    shutil_which := __import__("shutil").which
)("brave-browser") or shutil_which("brave-browser-stable") or shutil_which("brave")

DEBUGGER_ADDRESS = "127.0.0.1:9222"
AUTO_BRAVE_PROFILE_DIR = "/tmp/brave-selenium"


def wait_for_debugger(address: str, timeout_seconds: int = 45) -> bool:
    host, port = address.split(":")
    port = int(port)
    start = time.time()

    while time.time() - start < timeout_seconds:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(1)
            if sock.connect_ex((host, port)) == 0:
                return True
        time.sleep(1)
    return False


def ensure_debug_brave_running(address: str):
    if wait_for_debugger(address, timeout_seconds=2):
        return None

    if not BRAVE_BINARY_PATH:
        raise FileNotFoundError("Brave executable not found. Install Brave and retry.")

    launch_cmd = [
        BRAVE_BINARY_PATH,
        "--remote-debugging-port=9222",
        f"--user-data-dir={AUTO_BRAVE_PROFILE_DIR}",
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-dev-shm-usage",
        "--disable-gpu",
        "--no-sandbox",
    ]

    process = subprocess.Popen(launch_cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if not wait_for_debugger(address, timeout_seconds=30):
        process.terminate()
        raise RuntimeError("Failed to start Brave in debug mode automatically.")
    return process


def attach_to_existing_browser(address: str):
    options = Options()
    if BRAVE_BINARY_PATH:
        options.binary_location = BRAVE_BINARY_PATH
    options.add_experimental_option("debuggerAddress", address)
    return webdriver.Chrome(options=options)


def click_expand_buttons(driver):
    xpaths = [
        "//button[contains(., 'more comments')]",
        "//button[contains(., 'repl') and contains(., 'more')]",
        "//button[contains(., 'Show more')]",
        "//button[contains(., 'see more')]",
    ]

    for xpath in xpaths:
        buttons = driver.find_elements(By.XPATH, xpath)
        for button in buttons:
            try:
                driver.execute_script("arguments[0].click();", button)
                time.sleep(0.3)
            except Exception:
                pass


def collect_comment_boxes(driver):
    boxes = driver.find_elements(By.XPATH, "//div[contains(@class,'comments-comment-item')]")
    texts = []

    for box in boxes:
        try:
            raw = (box.get_attribute("innerText") or "").strip()
            if raw:
                texts.append(raw)
        except Exception:
            pass

    return texts


def load_all_and_collect(driver, max_rounds: int = 120):
    seen = set()
    ordered = []
    stable_rounds = 0

    for _ in range(max_rounds):
        click_expand_buttons(driver)
        time.sleep(random.uniform(0.8, 1.5))

        current_texts = collect_comment_boxes(driver)
        new_added = 0
        for text in current_texts:
            normalized = " ".join(text.split())
            if normalized not in seen:
                seen.add(normalized)
                ordered.append(text)
                new_added += 1

        driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
        time.sleep(random.uniform(1.2, 2.2))

        if new_added == 0:
            stable_rounds += 1
        else:
            stable_rounds = 0

        if stable_rounds >= 5:
            break

    return ordered


def save_raw_comments(comments):
    chunks = []
    for idx, text in enumerate(comments, start=1):
        chunks.append(f"===== COMMENT BOX {idx} =====\n{text}\n")

    OUTPUT_FILE.write_text("\n".join(chunks), encoding="utf-8")


def main():
    brave_process = ensure_debug_brave_running(DEBUGGER_ADDRESS)
    driver = attach_to_existing_browser(DEBUGGER_ADDRESS)

    try:
        driver.get(POST_URL)
        time.sleep(5)

        comments = load_all_and_collect(driver)
        save_raw_comments(comments)

        print(f"Saved {len(comments)} full visible comment boxes to {OUTPUT_FILE}")
    finally:
        try:
            driver.quit()
        except Exception:
            pass

        if brave_process is not None:
            try:
                brave_process.terminate()
            except Exception:
                pass


if __name__ == "__main__":
    main()
