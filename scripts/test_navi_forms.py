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
            ("Tsatxon ayutraläo krr a pol oeti nolìn.", "äo"),  # an adposition after its noun
            ("Eywa ngahu.", "hu"),
            ("Txong hufwesru 'ulte.", "sru"),
            ("Trr'ongta Txon'ongvay po tolìran.", "vay"),
            ("Ro salik a mì sìrey, oe holum.", "lik"),  # tsa- lenited after an adposition
            ("Fori tsafnetìkusar ke lu leha'.", "kar"),  # the gerund, tì- with ‹us›
            ("Koren A'awve Tìruseyä 'Awsiteng", "rey"),
            ("Oel na'rìngit tarmok.", "<er>"),  # ‹arm›: ‹am› with ‹er›
            ("Fwa syaw por ``kalweyaveng'' lu muiä.", "kalweyaveng"),  # in quotes
            ("Lu ``olo''' a lì'u.", "olo'"),  # a glottal stop before the closing mark
            ("Oe tilvaron.", "<ol>"),  # ‹ilv›: ‹iv› with ‹ol›
            ("Oe tilvaron.", "<iv>"),
            ("Oe tasyaron.", "<ay>"),
        ):
            with self.subTest(word=word):
                self.assertTrue(shows(tokens(sentence), word))

    def test_another_word_does_not(self) -> None:
        for sentence, word in (
            ("Kaltxì.", "kxu"),
            ("Oe lu tute.", "taron"),
            ("Ayoe ke wasyem.", "<us>"),
            ("Lu tìkangkem.", "kem"),  # no adposition: not shown at a word's end
            ("Tawtute lu.", "ta"),  # an adposition stands after its noun, not before
            ("Tìrey lu lor.", "rey"),  # tì- without ‹us› is another word
        ):
            with self.subTest(word=word):
                self.assertFalse(shows(tokens(sentence), word))


if __name__ == "__main__":
    unittest.main()
