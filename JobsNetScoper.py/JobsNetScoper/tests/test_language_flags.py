"""Language flags stay portable, font-independent, and visibly rendered."""

import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import unittest
import xml.etree.ElementTree as ET

from PySide6.QtCore import QByteArray, QSize
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication

from netscope.gui.i18n import SUPPORTED_LANGUAGES
from netscope.gui.language_flags import FLAG_COUNTRIES, LANGUAGE_FLAGS, flag_svg_bytes, language_icon


class LanguageFlagTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_mapping_preserves_requested_chinese_and_tibetan_badges(self):
        self.assertEqual(set(SUPPORTED_LANGUAGES), set(LANGUAGE_FLAGS))
        for code in ("zh_CN", "zh_TW", "bo"):
            self.assertEqual("CN", LANGUAGE_FLAGS[code])
        self.assertEqual({"CN", "US", "JP", "FR", "ES", "DE", "RU", "KR"}, FLAG_COUNTRIES)

    def test_all_country_assets_are_self_contained_valid_vectors(self):
        for country in FLAG_COUNTRIES:
            with self.subTest(country=country):
                data = flag_svg_bytes(country)
                root = ET.fromstring(data)
                self.assertTrue(QSvgRenderer(QByteArray(data)).isValid())
                self.assertGreater(float(root.get("width")), 0)
                self.assertGreater(float(root.get("height")), 0)
                self.assertNotIn(b"<image", data)
                self.assertNotIn(b"<text", data)
                self.assertNotIn(b"href=", data)

    def test_icons_fill_a_rectangular_slot_without_losing_flag_colours(self):
        for code in SUPPORTED_LANGUAGES:
            with self.subTest(language=code):
                result = language_icon(code)
                self.assertFalse(result.isNull())
                image = result.pixmap(QSize(24, 18), 2).toImage()
                self.assertEqual(48, image.width())
                self.assertEqual(36, image.height())
                opaque = []
                colours = set()
                for y in range(image.height()):
                    for x in range(image.width()):
                        c = image.pixelColor(x, y)
                        if c.alpha() > 230:
                            opaque.append((x, y))
                            colours.add((c.red(), c.green(), c.blue()))
                self.assertGreater(len(opaque), 900)
                self.assertGreater(len(colours), 2)
                self.assertGreaterEqual(max(x for x, _ in opaque) - min(x for x, _ in opaque), 44)
                self.assertEqual(0, image.pixelColor(0, 0).alpha())

    def test_system_and_unrecognised_locales_use_globe(self):
        system = language_icon("system").pixmap(24, 24).toImage()
        unknown = language_icon("invalid-locale").pixmap(24, 24).toImage()
        self.assertFalse(system.isNull())
        self.assertEqual(system, unknown)
        self.assertNotEqual(system, language_icon("zh_CN").pixmap(24, 24).toImage())

    def test_chinese_aliases_preserve_flag_including_hant(self):
        expected = language_icon("zh_CN").pixmap(24, 18).toImage()
        for code in ("zh-Hans", "zh-Hant", "zh_TW", "bo_CN"):
            self.assertEqual(expected, language_icon(code).pixmap(24, 18).toImage())

    def test_missing_or_unexpected_country_is_not_silently_substituted(self):
        with self.assertRaises(ValueError):
            flag_svg_bytes("../icons/app")
        self.assertEqual(flag_svg_bytes("CN"), flag_svg_bytes("cn"))


if __name__ == "__main__":
    unittest.main()
