"""Optional browser smoke check; requires playwright and Chromium."""
import os,sys
from playwright.sync_api import sync_playwright
url=sys.argv[1] if len(sys.argv)>1 else "http://127.0.0.1:8000"
with sync_playwright() as p:
    browser=p.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH","/usr/bin/chromium"),headless=True,args=["--no-sandbox"])
    page=browser.new_page(viewport={"width":1440,"height":1050})
    errors=[];page.on("pageerror",lambda e: errors.append(str(e)))
    page.goto(url);page.wait_for_selector(".dish-card");page.screenshot(path="/tmp/twiggy-desktop.png",full_page=True)
    page.locator("#chatInput").fill("order something spicy under 300 that arrives in 30 minutes, no peanuts, I am vegetarian")
    page.locator("#sendButton").click();page.wait_for_selector(".response-actions")
    assert "₹0" != page.locator("#cartTotal").inner_text()
    page.locator(".response-actions button").first.click()
    page.wait_for_selector("#orderPanel:not([hidden])")
    page.screenshot(path="/tmp/twiggy-order.png",full_page=True)
    page.set_viewport_size({"width":390,"height":844});page.screenshot(path="/tmp/twiggy-mobile.png",full_page=True)
    assert not errors,errors
    print("Browser smoke passed: responsive render, chat, cart and explicit order confirmation.")
    browser.close()
