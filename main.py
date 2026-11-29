import os
import re
import time
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from bs4 import BeautifulSoup
from datetime import datetime
from ics import Calendar, Event
from ics.grammar.parse import ContentLine

# Helper function to map Thai months to English
def map_thai_month_to_english():
    return {
        'มกราคม': 'January', 'กุมภาพันธ์': 'February', 'มีนาคม': 'March', 'เมษายน': 'April',
        'พฤษภาคม': 'May', 'มิถุนายน': 'June', 'กรกฎาคม': 'July', 'สิงหาคม': 'August',
        'กันยายน': 'September', 'ตุลาคม': 'October', 'พฤศจิกายน': 'November', 'ธันวาคม': 'December'
    }

THAI_WEEKDAYS = {
    'วันจันทร์': 0, 'วันอังคาร': 1, 'วันพุธ': 2, 'วันพฤหัสบดี': 3,
    'วันศุกร์': 4, 'วันเสาร์': 5, 'วันอาทิตย์': 6,
}

# The BOT page has no reliable year heading, but every item shows its weekday.
# Find the year (nearest to today_year) where all (month, day, weekday) entries match.
def infer_year_from_weekdays(entries, today_year, window=5):
    if not entries:
        return None
    for offset in sorted(range(-window, window + 1), key=lambda o: (abs(o), -o)):
        year = today_year + offset
        try:
            if all(datetime(year, m, d).weekday() == w for m, d, w in entries):
                return year
        except ValueError:  # e.g. Feb 29 in a non-leap year
            continue
    return None

BOT_URL = "https://www.bot.or.th/th/financial-institutions-holiday.html"
YEAR_TITLE_SELECTOR = ".section-title h3"
NEXT_YEAR_SELECTOR = ".section-title .arrow-next .right"
MAX_YEARS = 10  # safety cap for the next-year loop

def year_label(page_source):
    """Text of the year header on the page (e.g. '2569'), or None."""
    node = BeautifulSoup(page_source, 'html.parser').select_one(YEAR_TITLE_SELECTOR)
    return node.text.strip() if node and node.text.strip() else None

def year_from_label(label):
    """Convert a page year label to a Christian Era year (accepts BE or CE)."""
    match = re.search(r'\d{4}', label or '')
    if not match:
        return None
    year = int(match.group(0))
    return year - 543 if year >= 2400 else year

# Parse one page of holidays. Year source: page year header, else weekday names,
# else page title, else today's year.
def parse_holidays(page_source, today_year):
    soup = BeautifulSoup(page_source, 'html.parser')
    holidays = []
    month_mapping = map_thai_month_to_english()

    target_year = today_year  # Last-resort fallback
    page_title = soup.find('h1', class_='page-title')
    if page_title and page_title.text:
        title_year = year_from_label(page_title.text)
        if title_year:
            target_year = title_year

    raw = []
    for month_group in soup.select(".holiday-group"):
        month_name = month_group.select_one(".month-title h3")
        if not month_name:
            continue

        month_english = month_mapping.get(month_name.text.strip(), None)
        if not month_english:
            continue

        for item in month_group.select(".month-holiday-item"):
            try:
                date_text = item.select_one(".item-desc h3:nth-child(1)")
                holiday_name = item.select_one(".item-desc h3:nth-child(2)")

                if not date_text or not holiday_name:
                    continue

                parts = date_text.text.split()
                day = int(parts[1])
                month_num = list(month_mapping.values()).index(month_english) + 1
                raw.append((month_num, day, THAI_WEEKDAYS.get(parts[0]), holiday_name.text.strip()))
            except Exception:
                continue

    entries = [(m, d, w) for m, d, w, _ in raw if w is not None]
    target_year = (
        year_from_label(year_label(page_source))
        or infer_year_from_weekdays(entries, today_year)
        or target_year
    )

    for month_num, day, _, name in raw:
        try:
            holiday_date = datetime(target_year, month_num, day)
        except ValueError:
            continue
        holidays.append({
            'date': holiday_date,
            'name': name,
            'description': f"Holiday observed on {holiday_date.strftime('%d %B %Y')}.",
            'location': "Thailand"
        })
    return holidays

# Click the next-year arrow. Returns True if the page moved to another year.
def go_to_next_year(driver):
    before = year_label(driver.page_source)
    if before is None:
        return False
    try:
        arrow = driver.find_element(By.CSS_SELECTOR, NEXT_YEAR_SELECTOR)
        driver.execute_script("arguments[0].click();", arrow)
    except Exception:
        return False
    for _ in range(25):  # up to ~5 seconds
        current = year_label(driver.page_source)
        # The header disappears while the page re-renders, so wait for a real new label.
        if current is not None and current != before:
            return True
        time.sleep(0.2)
    return False

# Scrape holiday data for every year the Bank of Thailand website offers
def get_bot_holidays_with_selenium():
    options = webdriver.ChromeOptions()
    options.add_argument("--headless")
    options.add_argument("--disable-gpu")
    options.add_argument("--no-sandbox")
    driver = webdriver.Chrome(options=options)

    try:
        driver.get(BOT_URL)

        # Handle cookie pop-up
        try:
            WebDriverWait(driver, 10).until(
                EC.element_to_be_clickable((By.CLASS_NAME, "recommended-cookies-button"))
            ).click()
        except Exception:
            pass

        all_holidays = []
        seen_years = set()
        for _ in range(MAX_YEARS):
            page_holidays = parse_holidays(driver.page_source, datetime.now().year)
            if not page_holidays:
                break
            year = page_holidays[0]['date'].year
            if year in seen_years:
                break
            seen_years.add(year)
            all_holidays.extend(page_holidays)
            if not go_to_next_year(driver):
                break

        return all_holidays

    finally:
        driver.quit()

# Create an .ics file from the holiday data
def create_ics_file(holidays, project_name="thai_bank_holidays"):
    import uuid
    import arrow
    from ics import Calendar, Event
    from ics.grammar.parse import ContentLine

    # Filter out any holidays with None dates
    valid_holidays = [h for h in holidays if h['date'] is not None]
    if not valid_holidays:
        print("No valid holidays to write.")
        return

    # Determine calendar year and setup output path
    year = valid_holidays[0]['date'].year
    filename = f"{project_name}_{year}.ics"
    output_dir = "output"
    os.makedirs(output_dir, exist_ok=True)
    filepath = os.path.join(output_dir, filename)

    # Configure calendar properties
    calendar = Calendar(creator="-//Thailand Bank Holidays//EN")
    calendar.extra.append(ContentLine(name="X-WR-CALNAME", value=f"Thailand Holidays {year}"))
    calendar.extra.append(ContentLine(name="X-WR-CALDESC", value="Official holidays in Thailand."))
    calendar.extra.append(ContentLine(name="X-WR-TIMEZONE", value="Asia/Bangkok"))
    calendar.extra.append(ContentLine(name="METHOD", value="PUBLISH"))
    calendar.extra.append(ContentLine(name="CALSCALE", value="GREGORIAN"))

    # Use arrow for timestamp handling
    now = arrow.now()

    for holiday in valid_holidays:
        event = Event()
        event.name = holiday['name']

        # Convert Python datetime to Arrow object that ics can use
        event.begin = arrow.get(holiday['date'])

        # Mark as an all-day event (MUST be called after setting begin)
        event.make_all_day()

        # Set required properties
        event.created = now
        event.last_modified = now
        event.description = holiday['description']
        event.location = holiday['location']

        # Stable UID (same date + name -> same UID) so re-importing updates events instead of duplicating
        event.uid = str(uuid.uuid5(uuid.NAMESPACE_URL, f"bot-thai-bank-holiday2ics/{holiday['date']:%Y-%m-%d}/{holiday['name']}"))

        # Add property for iOS compatibility
        event.extra.append(ContentLine(name="X-APPLE-TRAVEL-ADVISORY-BEHAVIOR", value="AUTOMATIC"))

        calendar.events.add(event)

    # Write calendar to file
    with open(filepath, 'w', encoding='utf-8') as f:
        f.writelines(calendar)
    print(f"File {filepath} created successfully.")

# Main function to scrape holidays and generate one .ics file per year
def main():
    holidays = get_bot_holidays_with_selenium()
    if not holidays:
        print("No holidays found.")
        return
    for year in sorted({h['date'].year for h in holidays}):
        create_ics_file([h for h in holidays if h['date'].year == year])

if __name__ == "__main__":
    main()
