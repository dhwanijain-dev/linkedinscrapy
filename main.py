import time
import random
import re
import os
import shutil
import socket
import subprocess
import getpass
import pandas as pd

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC

# ---------------- CONFIG ----------------
POST_URL = "https://www.linkedin.com/posts/anshhtiwari_hiring-startups-growth-activity-7447179162462863360-Cm7q?utm_source=social_share_send&utm_medium=member_desktop_web&rcm=ACoAAEkqXG0Bp_Jjgva-q-5MVfYsel64D1KEVw0"
LOGIN_URL = "https://www.linkedin.com/login"

# Brave config (uses your already logged-in Brave profile)
BRAVE_BINARY_PATH = shutil.which("brave-browser") or shutil.which("brave-browser-stable") or shutil.which("brave")
IS_SNAP_BRAVE = bool(BRAVE_BINARY_PATH and BRAVE_BINARY_PATH.startswith("/snap/"))
if IS_SNAP_BRAVE:
    BRAVE_USER_DATA_DIR = os.path.expanduser("~/snap/brave/current/.config/BraveSoftware/Brave-Browser")
else:
    BRAVE_USER_DATA_DIR = os.path.expanduser("~/.config/BraveSoftware/Brave-Browser")
PROFILE_DIRECTORY = "Default"  # or "Profile 1"
DEBUGGER_ADDRESS = "127.0.0.1:9222"
AUTO_BRAVE_PROFILE_DIR = "/tmp/brave-selenium"

# Preferred: set via environment variables to avoid hardcoding secrets
LINKEDIN_EMAIL = os.getenv("LINKEDIN_EMAIL", "")
LINKEDIN_PASSWORD = os.getenv("LINKEDIN_PASSWORD", "")
# ---------------------------------------

def wait_for_debugger(address, timeout_seconds=45):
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


def attach_to_existing_browser(address):
    options = Options()
    if BRAVE_BINARY_PATH:
        options.binary_location = BRAVE_BINARY_PATH
    options.add_experimental_option("debuggerAddress", address)
    return webdriver.Chrome(options=options)


def ensure_debug_brave_running(address):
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


def login_linkedin(driver, email, password):
    driver.get(LOGIN_URL)
    time.sleep(3)

    current_url = driver.current_url.lower()
    if "/feed" in current_url:
        print("LinkedIn session already active. Skipping login.")
        return

    wait = WebDriverWait(driver, 20)

    username_input = wait.until(EC.presence_of_element_located((By.ID, "username")))
    password_input = wait.until(EC.presence_of_element_located((By.ID, "password")))

    username_input.clear()
    username_input.send_keys(email)
    password_input.clear()
    password_input.send_keys(password)

    sign_in_btn = wait.until(EC.element_to_be_clickable((By.XPATH, "//button[@type='submit']")))
    sign_in_btn.click()

    time.sleep(4)
    current_url = driver.current_url.lower()
    if "checkpoint" in current_url or "challenge" in current_url:
        print("LinkedIn requires extra verification (captcha/OTP). Complete it in browser.")
        input("After verification and successful login, press Enter to continue...")


brave_process = ensure_debug_brave_running(DEBUGGER_ADDRESS)
driver = attach_to_existing_browser(DEBUGGER_ADDRESS)

if not LINKEDIN_EMAIL:
    LINKEDIN_EMAIL = input("Enter LinkedIn email: ").strip()
if not LINKEDIN_PASSWORD:
    LINKEDIN_PASSWORD = getpass.getpass("Enter LinkedIn password: ")

login_linkedin(driver, LINKEDIN_EMAIL, LINKEDIN_PASSWORD)

# Open LinkedIn post
driver.get(POST_URL)
time.sleep(5)

# ---------------- LOAD ALL COMMENTS ----------------
def load_all_comments():
    last_height = driver.execute_script("return document.body.scrollHeight")

    for _ in range(20):  # adjust based on number of comments
        driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
        time.sleep(random.uniform(2, 4))

        # Click "load more comments" buttons if present
        try:
            buttons = driver.find_elements(By.XPATH, "//button[contains(., 'more comments')]")
            for btn in buttons:
                driver.execute_script("arguments[0].click();", btn)
                time.sleep(1)
        except:
            pass

        new_height = driver.execute_script("return document.body.scrollHeight")
        if new_height == last_height:
            break
        last_height = new_height

load_all_comments()

# ---------------- EXTRACT DATA ----------------
names = []
profile_links = []
comments_text = []
emails = []
colleges = []
college_cache = {}


def extract_email(text):
    match = re.search(r"[A-Za-z0-9._%+-]+@gmail\.com", text, re.IGNORECASE)
    if match:
        return match.group(0)
    return ""


def extract_comment_text(block):
    comment_xpaths = [
        ".//span[contains(@class,'comments-comment-item-content-body')]",
        ".//span[contains(@class,'break-words')]",
        ".//div[contains(@class,'update-components-text')]",
        ".//div[contains(@class,'comments-comment-item__main-content')]",
    ]
    for xpath in comment_xpaths:
        try:
            value = block.find_element(By.XPATH, xpath).text.strip()
            if value:
                return value
        except:
            pass

    try:
        fallback = block.get_attribute("innerText") or ""
        return " ".join([line.strip() for line in fallback.splitlines() if line.strip()])
    except:
        return ""


def extract_college_from_profile(profile_url):
    if not profile_url:
        return ""

    if profile_url in college_cache:
        return college_cache[profile_url]

    original_window = driver.current_window_handle
    college_name = ""

    try:
        driver.execute_script("window.open('about:blank', '_blank');")
        driver.switch_to.window(driver.window_handles[-1])
        driver.get(profile_url.rstrip("/") + "/details/education/")
        time.sleep(2)

        selectors = [
            "//main//li//span[@aria-hidden='true']",
            "//main//section[contains(@id,'education')]//span[@aria-hidden='true']",
        ]

        for selector in selectors:
            elements = driver.find_elements(By.XPATH, selector)
            for element in elements:
                value = element.text.strip()
                if not value:
                    continue
                if any(char.isdigit() for char in value):
                    continue
                lowered = value.lower()
                if lowered in {"education", "degree", "field of study", "activities and societies"}:
                    continue
                college_name = value
                break
            if college_name:
                break
    except:
        college_name = ""
    finally:
        if len(driver.window_handles) > 1:
            driver.close()
        driver.switch_to.window(original_window)

    college_cache[profile_url] = college_name
    return college_name

comment_blocks = driver.find_elements(By.XPATH, "//div[contains(@class,'comments-comment-item')]")

for block in comment_blocks:
    try:
        name = block.find_element(By.XPATH, ".//span[contains(@class,'comments-post-meta__name-text')]").text.strip()
    except:
        name = ""

    try:
        profile = block.find_element(By.XPATH, ".//a[contains(@href,'/in/')]").get_attribute("href")
    except:
        profile = ""

    comment = extract_comment_text(block)

    names.append(name)
    profile_links.append(profile)
    comments_text.append(comment)
    emails.append(extract_email(comment))
    colleges.append(extract_college_from_profile(profile))

# ---------------- CLEAN DATA ----------------
data = pd.DataFrame({
    "Name": names,
    "Profile URL": profile_links,
    "Comment": comments_text,
    "Email": emails,
    "College": colleges,
})

# Remove duplicates
data = data.drop_duplicates(subset=["Profile URL"])

# ---------------- SAVE TO EXCEL ----------------
output_file = "linkedin_candidates.xlsx"
data.to_excel(output_file, index=False)

print(f"Saved {len(data)} candidates to {output_file}")

driver.quit()

if brave_process is not None:
    try:
        brave_process.terminate()
    except PermissionError:
        pass
    except ProcessLookupError:
        pass