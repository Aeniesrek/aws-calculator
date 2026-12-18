"""ブラウザ操作による結合テスト（Selenium）。

デプロイ済み環境のURLを環境変数 BASE_URL に入れて実行する。
例: BASE_URL=http://xxxx.ap-northeast-1.elb.amazonaws.com pytest tests/e2e
"""

import os
import uuid

import pytest
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

BASE_URL = os.getenv("BASE_URL")

pytestmark = pytest.mark.skipif(not BASE_URL, reason="BASE_URL が未設定")


@pytest.fixture
def driver():
    options = webdriver.ChromeOptions()
    options.add_argument("--headless=new")
    options.add_argument("--no-sandbox")
    options.add_argument("--window-size=1280,900")
    # 証明書なし(HTTP)のALBでも開けるよう、ChromeのHTTPS優先モードを無効化する。
    # 有効だとHTTPサイトの前に警告画面が挟まり、titleが空・要素が見つからない状態になる。
    # 独自ドメイン＋ACM証明書でHTTPS化したら不要。
    options.add_argument(
        "--disable-features=HttpsUpgrades,HttpsFirstBalancedModeAutoEnable,"
        "HttpsFirstModeV2ForEngagedSites"
    )
    d = webdriver.Chrome(options=options)
    d.implicitly_wait(5)
    yield d
    d.quit()


def click_keys(driver, keys: str):
    for k in keys:
        driver.find_element(By.CSS_SELECTOR, f'[data-key="{k}"]').click()


def test_page_loads(driver):
    driver.get(BASE_URL)
    assert "AWS Calculator" in driver.title


def test_calculate_with_buttons(driver):
    driver.get(BASE_URL)
    click_keys(driver, "12+30")
    driver.find_element(By.ID, "btn-equals").click()
    WebDriverWait(driver, 10).until(
        EC.text_to_be_present_in_element_value((By.ID, "display"), "42")
    )


def test_history_is_recorded(driver):
    """入力した式がDBに記録され、履歴に表示されること。"""
    driver.get(BASE_URL)
    # 他のテスト実行と区別できるユニークな式にする
    n = int(uuid.uuid4().int % 900000) + 100000
    expression = f"{n}+1"
    display = driver.find_element(By.ID, "display")
    display.send_keys(expression)
    driver.find_element(By.ID, "btn-equals").click()
    WebDriverWait(driver, 10).until(
        EC.text_to_be_present_in_element((By.ID, "history"), f"{expression} = {n + 1}")
    )


def test_error_message(driver):
    driver.get(BASE_URL)
    driver.find_element(By.ID, "display").send_keys("1/0")
    driver.find_element(By.ID, "btn-equals").click()
    WebDriverWait(driver, 10).until(
        EC.text_to_be_present_in_element((By.ID, "error"), "0で割る")
    )
