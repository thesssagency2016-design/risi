import pandas as pd
import requests
from urllib.parse import quote
import os
import time
import random
import re
from pathlib import Path
from datetime import datetime

# ==================== CONFIG ====================
EXCEL_FILE = "names.xlsx"
OUTPUT_DIR = "downloaded_images"
PROGRESS_FILE = "completed_ids.txt"
LOG_FILE = "log.txt"
BATCH_SIZE = 10
MAX_DOWNLOADS_PER_RUN = 20          # ← Maximum new downloads per run

# Human-like randomized delays
MIN_DELAY = 2.8
MAX_DELAY = 6.5
MIN_BATCH_DELAY = 18
MAX_BATCH_DELAY = 40

BASE_URL = "https://www.skgferp.in/student/Document-Library/Student/GARDEN%20HIGH%20SCHOOL/ICSE/ICSE%202024-25/{id}/{id}.jpg"
# =================================================


USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:123.0) Gecko/20100101 Firefox/123.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.3 Safari/605.1.15",
]


def log(message: str):
    """Write to both console and log.txt"""
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{timestamp}] {message}"
    print(line)
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def clean_filename(name: str) -> str:
    name = re.sub(r'[<>:"/\\|?*]', '', str(name))
    return name.strip()


def load_completed() -> set:
    if not Path(PROGRESS_FILE).exists():
        return set()
    with open(PROGRESS_FILE, "r", encoding="utf-8") as f:
        return {line.strip() for line in f if line.strip()}


def mark_completed(stt_id: str):
    with open(PROGRESS_FILE, "a", encoding="utf-8") as f:
        f.write(f"{stt_id}\n")


def get_headers():
    return {
        "User-Agent": random.choice(USER_AGENTS),
        "Accept": "image/avif,image/webp,image/apng,image/svg+xml,image/*,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
        "Accept-Encoding": "gzip, deflate, br",
        "Connection": "keep-alive",
        "Sec-Fetch-Dest": "image",
        "Sec-Fetch-Mode": "no-cors",
        "Sec-Fetch-Site": "cross-site",
        "Cache-Control": "no-cache",
        "Pragma": "no-cache",
    }


def download_image(stt_id: str, full_name: str, completed: set) -> bool:
    stt_id = str(stt_id).strip()
    full_name = str(full_name).strip()

    if stt_id in completed:
        log(f"SKIP (already done) | {full_name} | ID: {stt_id}")
        return True

    safe_name = clean_filename(full_name)
    save_path = Path(OUTPUT_DIR) / f"{safe_name}.jpg"

    if save_path.exists():
        mark_completed(stt_id)
        log(f"SKIP (file exists) | {full_name} | ID: {stt_id}")
        return True

    encoded_id = quote(stt_id)
    url = BASE_URL.format(id=encoded_id)

    log(f"TRYING | {full_name} | ID: {stt_id}")

    try:
        response = requests.get(url, headers=get_headers(), timeout=45)

        if response.status_code != 200:
            log(f"ERROR {response.status_code} | {full_name} | ID: {stt_id} | {response.reason}")
            return False

        content_type = response.headers.get("Content-Type", "").lower()
        if "image" not in content_type:
            log(f"ERROR (not image) | {full_name} | ID: {stt_id} | Content-Type: {content_type}")
            return False

        with open(save_path, "wb") as f:
            f.write(response.content)

        mark_completed(stt_id)
        log(f"SUCCESS | {full_name} | ID: {stt_id} | Saved as {save_path.name}")
        return True

    except requests.exceptions.Timeout:
        log(f"ERROR (timeout) | {full_name} | ID: {stt_id}")
        return False
    except requests.exceptions.RequestException as e:
        log(f"ERROR (request failed) | {full_name} | ID: {stt_id} | {str(e)}")
        return False
    except Exception as e:
        log(f"ERROR (unexpected) | {full_name} | ID: {stt_id} | {str(e)}")
        return False


def main():
    os.makedirs(OUTPUT_DIR, exist_ok=True)

    log("=" * 70)
    log("NEW RUN STARTED")
    log(f"Max downloads this run: {MAX_DOWNLOADS_PER_RUN}")
    log("=" * 70)

    if not Path(EXCEL_FILE).exists():
        log(f"FATAL: '{EXCEL_FILE}' not found.")
        return

    df = pd.read_excel(EXCEL_FILE)

    if not {"Full Name", "ID"}.issubset(df.columns):
        log("FATAL: Excel must have columns exactly named 'Full Name' and 'ID'")
        log(f"Found columns: {list(df.columns)}")
        return

    df = df.dropna(subset=["Full Name", "ID"])
    df["Full Name"] = df["Full Name"].astype(str).str.strip()
    df["ID"] = df["ID"].astype(str).str.strip()

    completed = load_completed()
    total = len(df)
    already_done = sum(1 for x in df["ID"] if x in completed)
    remaining = total - already_done

    log(f"Total records     : {total}")
    log(f"Already completed : {already_done}")
    log(f"Remaining         : {remaining}")
    log("-" * 70)

    if remaining == 0:
        log("Nothing left to download.")
        return

    success = 0
    failed = 0
    attempted_this_run = 0

    for i in range(0, total, BATCH_SIZE):
        if attempted_this_run >= MAX_DOWNLOADS_PER_RUN:
            break

        batch = df.iloc[i : i + BATCH_SIZE]
        batch_num = i // BATCH_SIZE + 1

        batch_ids = set(batch["ID"].astype(str))
        if batch_ids.issubset(completed):
            continue

        log(f"--- Starting Batch {batch_num} ---")

        for _, row in batch.iterrows():
            if attempted_this_run >= MAX_DOWNLOADS_PER_RUN:
                log(f"Reached limit of {MAX_DOWNLOADS_PER_RUN} downloads for this run.")
                break

            stt_id = str(row["ID"])
            # Only count as an attempt if it's not already completed
            if stt_id in completed:
                continue

            attempted_this_run += 1
            ok = download_image(stt_id, row["Full Name"], completed)

            if ok:
                success += 1
                completed.add(stt_id)
            else:
                failed += 1

            # Random human-like delay
            delay = random.uniform(MIN_DELAY, MAX_DELAY)
            time.sleep(delay)

        if attempted_this_run >= MAX_DOWNLOADS_PER_RUN:
            break

        if i + BATCH_SIZE < total:
            batch_delay = random.uniform(MIN_BATCH_DELAY, MAX_BATCH_DELAY)
            log(f"Batch pause: sleeping {batch_delay:.1f} seconds...")
            time.sleep(batch_delay)

    log("-" * 70)
    log("RUN FINISHED")
    log(f"Attempted this run  : {attempted_this_run}")
    log(f"Successful this run : {success}")
    log(f"Failed this run     : {failed}")
    log(f"Total completed     : {len(completed)}")
    log("=" * 70)


if __name__ == "__main__":
    main()