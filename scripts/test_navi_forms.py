import unittest

from navi_forms import shows, tokens


class ShowsTests(unittest.TestCase):
    def test_inflected_forms_show_their_word(self) -> None:
        for sentence, word in (
            ("Oel poti tsole'a.", "tse'a"),  # infix
            ("Fayioangit ke tsole'a oe.", "ioang"),  # prefix, case ending
            ("Oe tolerkup.", "terkup"),
            ("Tsatsenge lehrrap lu.", "tseng"),  # tsa- before tsenge
            ("Ngeyä tsmuke lu sìltsan.", "nga"),  # ngeyä
            ("Fyape fko syaw ngar?", "fyape"),
            ("Poltxe pol san kaltxì.", "plltxe"),  # pseudo-vowel
            ("Po täpeykìyeverkeiup nìnäk.", "<äpeyk>"),
            ("Fayvrrtep fìtsenge lu kxanì.", "fay+"),
            ("Pamtseoyu lu po.", "-yu"),
        ):
            with self.subTest(word=word):
                self.assertTrue(shows(tokens(sentence), word))

    def test_another_word_does_not(self) -> None:
        for sentence, word in (("Kaltxì.", "kxu"), ("Oe lu tute.", "taron"), ("Ayoe ke wasyem.", "<us>")):
            with self.subTest(word=word):
                self.assertFalse(shows(tokens(sentence), word))


if __name__ == "__main__":
    unittest.main()
