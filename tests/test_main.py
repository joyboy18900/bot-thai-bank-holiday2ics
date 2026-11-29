import unittest
from unittest.mock import patch, MagicMock
import os
import re
import tempfile
from datetime import datetime
from main import get_bot_holidays_with_selenium, create_ics_file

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


if __name__ == "__main__":
    unittest.main()