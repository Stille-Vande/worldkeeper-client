"""Navigate through the same disclosure groups used by a person."""
from playwright.sync_api import expect

def navigate(page, view):
    expect(page.locator('#workspace')).to_be_visible()
    menu = page.locator('#menu-toggle')
    if menu.is_visible() and menu.get_attribute('aria-expanded') != 'true':
        menu.click()
    button = page.locator('[data-view="' + view + '"]')
    group = button.locator('xpath=ancestor::details[1]')
    if group.count() and not group.evaluate('node => node.open'):
        group.locator('summary').click()
    button.click()
