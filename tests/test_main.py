import unittest
from unittest.mock import patch, MagicMock
import os
import re
import tempfile
from datetime import datetime
import main as main_module
from main import get_bot_holidays_with_selenium, create_ics_file, infer_year_from_weekdays, parse_holidays

_patchers = []

def setUpModule():
    # Tests must not wait on real timers (cookie pop-up wait, year-change polling).
    for target in ("main.WebDriverWait", "main.time.sleep"):
        patcher = patch(target)
        patcher.start()
        _patchers.append(patcher)

def tearDownModule():
    for patcher in _patchers:
        patcher.stop()

class TestHolidayScraper(unittest.TestCase):
    @patch("main.webdriver.Chrome")
    def test_parse_valid_holiday_data(self, mock_webdriver):
        """Test parsing valid holiday data."""
        mock_driver = MagicMock()
        mock_webdriver.return_value = mock_driver
        mock_driver.page_source = """
        <h1 class="page-title">วันหยุดของสถาบันการเงิน ปี 2568</h1>
        <div class="holiday-group">
            <div class="month-title"><h3>มกราคม</h3></div>
            <div class="month-holiday-item">
                <div class="item-desc">
                    <h3>วันพุธ 1</h3>
                    <h3>วันขึ้นปีใหม่</h3>
                </div>
            </div>
        </div>
        """
        holidays = get_bot_holidays_with_selenium()
        self.assertEqual(len(holidays), 1)
        self.assertEqual(holidays[0]['name'], "วันขึ้นปีใหม่")
        self.assertEqual(holidays[0]['date'].strftime('%Y-%m-%d'), "2025-01-01")
        self.assertEqual(holidays[0]['location'], "Thailand")

    @patch("main.webdriver.Chrome")
    def test_year_from_buddhist_era_title_2569(self, mock_webdriver):
        """Year comes from the page title (BE 2569 -> 2026), not from today's date."""
        mock_driver = MagicMock()
        mock_webdriver.return_value = mock_driver
        mock_driver.page_source = """
        <h1 class="page-title">วันหยุดของสถาบันการเงิน ปี 2569</h1>
        <div class="holiday-group">
            <div class="month-title"><h3>มกราคม</h3></div>
            <div class="month-holiday-item">
                <div class="item-desc">
                    <h3>วันพฤหัสบดี 1</h3>
                    <h3>วันขึ้นปีใหม่</h3>
                </div>
            </div>
        </div>
        """
        holidays = get_bot_holidays_with_selenium()
        self.assertEqual(holidays[0]['date'].strftime('%Y-%m-%d'), "2026-01-01")

    @patch("main.webdriver.Chrome")
    def test_handle_missing_holiday_data(self, mock_webdriver):
        """Test handling missing holiday data."""
        mock_driver = MagicMock()
        mock_webdriver.return_value = mock_driver
        mock_driver.page_source = """
        <div class="holiday-group">
            <div class="month-title"><h3>มกราคม</h3></div>
            <div class="month-holiday-item">
                <div class="item-desc">
                    <h3>วันพุธ 1</h3>
                </div>
            </div>
        </div>
        """
        holidays = get_bot_holidays_with_selenium()
        self.assertEqual(len(holidays), 0)

    @patch("main.webdriver.Chrome")
    def test_handle_empty_page_source(self, mock_webdriver):
        """Test handling empty page source."""
        mock_driver = MagicMock()
        mock_webdriver.return_value = mock_driver
        mock_driver.page_source = ""
        holidays = get_bot_holidays_with_selenium()
        self.assertEqual(len(holidays), 0)

    @patch("main.webdriver.Chrome")
    def test_skip_invalid_month_name(self, mock_webdriver):
        """Test skipping invalid month names."""
        mock_driver = MagicMock()
        mock_webdriver.return_value = mock_driver
        mock_driver.page_source = """
        <div class="holiday-group">
            <div class="month-title"><h3>InvalidMonth</h3></div>
            <div class="month-holiday-item">
                <div class="item-desc">
                    <h3>วันพุธ 1</h3>
                    <h3>วันขึ้นปีใหม่</h3>
                </div>
            </div>
        </div>
        """
        holidays = get_bot_holidays_with_selenium()
        self.assertEqual(len(holidays), 0)

    @patch("main.webdriver.Chrome")
    def test_handle_no_holiday_groups(self, mock_webdriver):
        """Test handling no holiday groups."""
        mock_driver = MagicMock()
        mock_webdriver.return_value = mock_driver
        mock_driver.page_source = """
        <div class="no-holidays"></div>
        """
        holidays = get_bot_holidays_with_selenium()
        self.assertEqual(len(holidays), 0)

class TestStableUid(unittest.TestCase):
    def _uids(self, holidays):
        cwd = os.getcwd()
        with tempfile.TemporaryDirectory() as tmp:
            os.chdir(tmp)
            try:
                create_ics_file(holidays)
                with open(os.path.join("output", "thai_bank_holidays_2026.ics"), encoding="utf-8") as f:
                    return re.findall(r"^UID:(.+)$", f.read(), re.M)
            finally:
                os.chdir(cwd)

    def test_uid_is_same_across_runs(self):
        holidays = [
            {'date': datetime(2026, 1, 1), 'name': "วันขึ้นปีใหม่", 'description': "d", 'location': "Thailand"},
            {'date': datetime(2026, 4, 13), 'name': "วันสงกรานต์", 'description': "d", 'location': "Thailand"},
        ]
        first = self._uids(holidays)
        second = self._uids(holidays)
        self.assertEqual(len(first), 2)
        self.assertEqual(sorted(first), sorted(second))
        self.assertEqual(len(set(first)), 2)

    def test_same_holiday_in_different_years_gets_different_uid(self):
        def uid_for(year):
            cwd = os.getcwd()
            with tempfile.TemporaryDirectory() as tmp:
                os.chdir(tmp)
                try:
                    create_ics_file([{'date': datetime(year, 1, 1), 'name': "วันขึ้นปีใหม่", 'description': "d", 'location': "Thailand"}])
                    with open(os.path.join("output", f"thai_bank_holidays_{year}.ics"), encoding="utf-8") as f:
                        return re.findall(r"^UID:(.+)$", f.read(), re.M)[0]
                finally:
                    os.chdir(cwd)
        self.assertNotEqual(uid_for(2026), uid_for(2027))


class TestInferYear(unittest.TestCase):
    # (month, day, weekday) with Monday=0. 2026-01-01 is Thursday, 2026-04-13 is Monday.
    ENTRIES_2026 = [(1, 1, 3), (1, 2, 4), (4, 13, 0), (12, 31, 3)]

    def test_infers_year_from_weekdays(self):
        self.assertEqual(infer_year_from_weekdays(self.ENTRIES_2026, today_year=2026), 2026)

    def test_does_not_depend_on_today_when_data_differs(self):
        # Late 2025 run while the page already shows 2026 data must still give 2026.
        self.assertEqual(infer_year_from_weekdays(self.ENTRIES_2026, today_year=2025), 2026)

    def test_picks_nearest_year_when_pattern_repeats(self):
        # 2025-01-01 is Wednesday; same pattern as 2014 and 2031 (outside window or farther).
        self.assertEqual(infer_year_from_weekdays([(1, 1, 2)], today_year=2025), 2025)

    def test_works_for_every_year_up_to_2100(self):
        # Real calendar data: full-year entries, run during the year and the year before.
        from datetime import date, timedelta
        for year in range(2026, 2101):
            days = [date(year, 1, 1) + timedelta(days=i) for i in (0, 1, 31, 102, 120, 364)]
            entries = [(d.month, d.day, d.weekday()) for d in days if d.year == year]
            for today in (year - 1, year):
                self.assertEqual(infer_year_from_weekdays(entries, today_year=today), year, (year, today))

    def test_returns_none_when_no_year_matches(self):
        self.assertIsNone(infer_year_from_weekdays([(1, 1, 3), (1, 2, 0)], today_year=2026))

    def test_returns_none_for_empty_entries(self):
        self.assertIsNone(infer_year_from_weekdays([], today_year=2026))

    def test_scraper_uses_weekday_year_over_title(self):
        with patch("main.webdriver.Chrome") as chrome:
            driver = MagicMock()
            chrome.return_value = driver
            driver.page_source = """
            <div class="holiday-group">
                <div class="month-title"><h3>มกราคม</h3></div>
                <div class="month-holiday-item"><div class="item-desc">
                    <h3>วันพฤหัสบดี 1</h3><h3>วันขึ้นปีใหม่</h3></div></div>
                <div class="month-holiday-item"><div class="item-desc">
                    <h3>วันศุกร์ 2</h3><h3>วันหยุดพิเศษ</h3></div></div>
            </div>
            <div class="holiday-group">
                <div class="month-title"><h3>เมษายน</h3></div>
                <div class="month-holiday-item"><div class="item-desc">
                    <h3>วันจันทร์ 13</h3><h3>วันสงกรานต์</h3></div></div>
            </div>
            """
            holidays = get_bot_holidays_with_selenium()
        self.assertEqual({h['date'].year for h in holidays}, {2026})


class TestIcsHeader(unittest.TestCase):
    def test_version_and_prodid_appear_once(self):
        cwd = os.getcwd()
        with tempfile.TemporaryDirectory() as tmp:
            os.chdir(tmp)
            try:
                create_ics_file([{'date': datetime(2026, 1, 1), 'name': "วันขึ้นปีใหม่", 'description': "d", 'location': "Thailand"}])
                with open(os.path.join("output", "thai_bank_holidays_2026.ics"), encoding="utf-8") as f:
                    text = f.read()
            finally:
                os.chdir(cwd)
        self.assertEqual(len(re.findall(r"^VERSION:", text, re.M)), 1)
        self.assertEqual(len(re.findall(r"^PRODID:", text, re.M)), 1)
        self.assertIn("PRODID:-//Thailand Bank Holidays//EN", text)


def year_page(year_be, first_weekday, first_day=1, with_item=True):
    item = f"""<div class="month-holiday-item"><div class="item-desc">
        <h3>{first_weekday} {first_day}</h3><h3>วันขึ้นปีใหม่</h3></div></div>""" if with_item else ""
    return f"""
    <div class="holiday-inner-section">
      <div class="section-title"><div class="title"><h3>{year_be}</h3>
        <div class="arrow-next"><i class="right"></i></div></div></div>
      <div class="holiday-group"><div class="month-title"><h3>มกราคม</h3></div>{item}</div>
    </div>"""


class FakeDriver:
    """Page that moves to the next year page when the right arrow is clicked."""
    def __init__(self, pages, blank_reads_after_click=0):
        self.pages = pages
        self.index = 0
        self.blank_reads = 0
        self.blank_reads_after_click = blank_reads_after_click
    @property
    def page_source(self):
        # The real page drops the year header for a moment while it re-renders.
        if self.blank_reads > 0:
            self.blank_reads -= 1
            return "<div></div>"
        return self.pages[self.index]
    def get(self, url):
        pass
    def find_element(self, *args):
        return object()
    def execute_script(self, script, *args):
        if self.index < len(self.pages) - 1:
            self.index += 1
            self.blank_reads = self.blank_reads_after_click
    def quit(self):
        pass


class TestSectionTitleYear(unittest.TestCase):
    def test_year_comes_from_section_title(self):
        holidays = parse_holidays(year_page(2570, "วันศุกร์"), today_year=2026)
        self.assertEqual(holidays[0]['date'].strftime('%Y-%m-%d'), "2027-01-01")

    def test_section_title_wins_over_weekday_guess(self):
        # Weekday says Thursday (2026) but the page header says 2570 (2027).
        holidays = parse_holidays(year_page(2570, "วันพฤหัสบดี"), today_year=2026)
        self.assertEqual(holidays[0]['date'].year, 2027)

    def test_accepts_christian_era_header(self):
        holidays = parse_holidays(year_page(2027, "วันศุกร์"), today_year=2026)
        self.assertEqual(holidays[0]['date'].year, 2027)


class TestAllYears(unittest.TestCase):
    def _scrape(self, pages, blank_reads_after_click=0):
        driver = FakeDriver(pages, blank_reads_after_click)
        with patch("main.webdriver.Chrome", return_value=driver):
            return get_bot_holidays_with_selenium()

    def test_waits_through_blank_page_while_year_header_re_renders(self):
        holidays = self._scrape(
            [year_page(2569, "วันพฤหัสบดี"), year_page(2570, "วันศุกร์")],
            blank_reads_after_click=3,
        )
        self.assertEqual(sorted(h['date'].year for h in holidays), [2026, 2027])

    def test_collects_every_year_until_arrow_stops_changing_page(self):
        holidays = self._scrape([year_page(2569, "วันพฤหัสบดี"), year_page(2570, "วันศุกร์")])
        self.assertEqual(sorted(h['date'].year for h in holidays), [2026, 2027])

    def test_stops_at_first_year_without_holidays(self):
        holidays = self._scrape([
            year_page(2569, "วันพฤหัสบดี"),
            year_page(2570, "วันศุกร์"),
            year_page(2571, "x", with_item=False),
        ])
        self.assertEqual(sorted(h['date'].year for h in holidays), [2026, 2027])

    def test_single_year_page_without_arrow_still_works(self):
        holidays = self._scrape([year_page(2569, "วันพฤหัสบดี")])
        self.assertEqual([h['date'].year for h in holidays], [2026])


class TestMainWritesOneFilePerYear(unittest.TestCase):
    def test_main_creates_a_file_for_each_year(self):
        holidays = [
            {'date': datetime(2026, 1, 1), 'name': "a", 'description': "d", 'location': "Thailand"},
            {'date': datetime(2027, 1, 1), 'name': "b", 'description': "d", 'location': "Thailand"},
            {'date': datetime(2027, 5, 1), 'name': "c", 'description': "d", 'location': "Thailand"},
        ]
        cwd = os.getcwd()
        with tempfile.TemporaryDirectory() as tmp:
            os.chdir(tmp)
            try:
                with patch("main.get_bot_holidays_with_selenium", return_value=holidays):
                    main_module.main()
                files = sorted(os.listdir("output"))
                with open(os.path.join("output", "thai_bank_holidays_2027.ics"), encoding="utf-8") as f:
                    events_2027 = f.read().count("BEGIN:VEVENT")
            finally:
                os.chdir(cwd)
        self.assertEqual(files, ["thai_bank_holidays_2026.ics", "thai_bank_holidays_2027.ics"])
        self.assertEqual(events_2027, 2)


if __name__ == "__main__":
    unittest.main()