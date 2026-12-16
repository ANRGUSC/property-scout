from playwright.sync_api import sync_playwright
from pathlib import Path
with sync_playwright() as p:
 browser=p.chromium.launch(headless=True)
 page=browser.new_page(viewport={'width':1220,'height':885})
 page.goto(Path("benchmark/dashboard.html").resolve().as_uri())
 page.screenshot(path='desktop.png')
 assert page.locator('#stats b').all_text_contents()==['1,000','100','58','30']
 page.select_option('#split','eval')
 page.select_option('#tier','symbol')
 assert page.locator('tbody tr').count()==2
 page.click('#reset');page.click('#next');assert '13–24' in page.inner_text('#range')
 page.fill('#find','nomatches');assert page.inner_text('#range')=='No matching records'
 page.set_viewport_size({'width':390,'height':850});page.click('#reset')
 assert page.evaluate('document.documentElement.scrollWidth')==390
 browser.close()
