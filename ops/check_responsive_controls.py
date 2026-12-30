"""Offline Chromium checks for the actual page/CSS and representative dynamic controls.

Run explicitly; this optional browser check is separate from the CPU demo tests.
No API calls, live data, service or listening socket is needed.
"""
import argparse
import re
import unittest
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "webui" / "static"
VIEWPORTS = [(320, 568), (375, 812), (430, 932), (768, 1024), (812, 375),
             (1440, 900), (1920, 1080), (2560, 1440), (3440, 1440)]
SELECTOR = 'button, a.btn, input[type="text"]'


def control_boxes(page):
    return page.locator(SELECTOR).evaluate_all("""elements => elements
      .filter(e => e.checkVisibility({opacityProperty: true, visibilityProperty: true})
        && !e.matches(':disabled,[aria-disabled="true"]'))
      .map(e => { const r = e.getBoundingClientRect();
        return {id: e.id, width: r.width, height: r.height, left: r.left, right: r.right}; })""")


class ResponsiveControls(unittest.TestCase):
    executable_path = None

    @classmethod
    def setUpClass(cls):
        cls.playwright = sync_playwright().start()
        cls.browser = cls.playwright.chromium.launch(executable_path=cls.executable_path)

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.playwright.stop()

    def page(self, viewport=(320, 568), touch=False):
        context = self.browser.new_context(viewport=dict(zip(('width', 'height'), viewport)),
                                           has_touch=touch, reduced_motion="reduce")
        self.addCleanup(context.close)
        context.route('**/*', lambda route: route.abort())
        page = context.new_page()
        html = (STATIC / 'index.html').read_text(encoding='utf-8')
        html = re.sub(r'<script\b[^>]*>.*?</script>', '', html, flags=re.S | re.I)
        page.set_content(html)
        for path in ('brand/szl-tokens.css', 'holo.css'):
            page.add_style_tag(content=(STATIC / path).read_text(encoding='utf-8'))
        page.locator('#qchips').evaluate("""element => { element.innerHTML =
          '<button id="chip-fixture" class="qchip pos"><b>Q01</b>temperature at cycle 50 level 0</button>'
          + '<button id="short-fixture" class="ghost">x</button>'
          + '<button id="disabled-fixture" class="ghost" disabled>unavailable</button>'; }""")
        page.locator('#tour').evaluate('element => element.hidden = false')
        return page

    def assert_targets(self, page):
        boxes = control_boxes(page)
        required = {'gTour', 'gHide', 'spin', 'reset', 'go', 'closeLoop', 'live',
                    'replay', 'tamper', 'view', 'liveAll', 'cmpRun', 'revRun',
                    'tourPrev', 'tourNext', 'tourEnd', 'q', 'chip-fixture', 'short-fixture'}
        self.assertLessEqual(required, {box['id'] for box in boxes})
        for box in boxes:
            self.assertGreaterEqual(box['width'], 44, box['id'])
            self.assertGreaterEqual(box['height'], 44, box['id'])
            self.assertGreaterEqual(box['left'], -0.5, box['id'])
            self.assertLessEqual(box['right'], page.viewport_size['width'] + 0.5, box['id'])
        self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth - innerWidth'), 2)

    def test_all_viewports_and_pointer_modes_have_44px_targets(self):
        for viewport in VIEWPORTS:
            for touch in (False, True):
                with self.subTest(viewport=viewport, touch=touch):
                    self.assert_targets(self.page(viewport, touch))

    def test_long_label_wraps_without_hiding_or_clipping(self):
        page = self.page()
        button = page.locator('#chip-fixture')
        button.evaluate("""e => { e.style.width='120px';
          e.textContent='One deliberately long accessible label without spaces: abcdefghijklmnopqrstuvwxyz'; }""")
        measured = button.evaluate("""e => ({width:e.getBoundingClientRect().width,
          height:e.getBoundingClientRect().height, client:e.clientWidth, scroll:e.scrollWidth,
          visible:e.checkVisibility(), overflow:getComputedStyle(e).overflowX})""")
        self.assertTrue(measured['visible'])
        self.assertEqual(measured['width'], 120)
        self.assertGreater(measured['height'], 44)
        self.assertLessEqual(measured['scroll'], measured['client'] + 1)
        self.assertNotEqual(measured['overflow'], 'hidden')

    def test_keyboard_focus_and_native_disabled_semantics_remain(self):
        page = self.page()
        page.keyboard.press('Tab')
        self.assertEqual(page.locator(':focus').get_attribute('class'), 'skip')
        page.keyboard.press('Tab')
        self.assertEqual(page.locator(':focus').get_attribute('id'), 'gTour')
        self.assertTrue(page.locator('#gTour').evaluate("e => e.matches(':focus-visible')"))
        self.assertGreater(float(page.locator('#gTour').evaluate("e => parseFloat(getComputedStyle(e).outlineWidth)")), 0)
        focus_box = page.locator('#gTour').bounding_box()
        self.assertGreaterEqual(focus_box['y'], 0)
        self.assertLessEqual(focus_box['y'] + focus_box['height'], page.viewport_size['height'])
        self.assertTrue(page.locator('#disabled-fixture').is_disabled())
        self.assertNotIn('disabled-fixture', [box['id'] for box in control_boxes(page)])

    def test_real_40px_regression_is_detected(self):
        page = self.page()
        page.locator('#short-fixture').evaluate("e => { e.style.minHeight='40px'; e.style.height='40px'; }")
        box = next(box for box in control_boxes(page) if box['id'] == 'short-fixture')
        self.assertEqual(box['height'], 40)
        with self.assertRaisesRegex(AssertionError, 'short-fixture'):
            self.assert_targets(page)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--chromium', help='existing Chromium executable; defaults to Playwright installation')
    args = parser.parse_args()
    ResponsiveControls.executable_path = args.chromium
    unittest.main(argv=['check_responsive_controls'], verbosity=2)
