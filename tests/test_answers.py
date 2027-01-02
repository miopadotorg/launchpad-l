import unittest

from launchpad_l.answers import answer


class AnswerTests(unittest.TestCase):
    def check(self, table):
        for query, expected in table.items():
            with self.subTest(query):
                self.assertEqual(answer(query), expected)

    def test_sums(self):
        self.check(
            {
                "12*7": "84",
                "0.1+0.2": "0.3",
                "2^10": "1024",
                "(3+4)×2 =": "14",
                "sqrt(16)": "4",
                "7 % 3": "1",
            }
        )

    def test_percentages_work_like_a_pocket_calculator(self):
        self.check({"15% of 80": "12", "200+10%": "220", "80 - 25%": "60", "50%*4": "2"})

    def test_conversions(self):
        self.check(
            {
                "10 km in mi": "6.21371 mi",
                "72 f to c": "22.22 °C",
                "5 in in cm": "12.7 cm",
                "3 m in kg": None,
            }
        )

    def test_app_names_are_not_sums(self):
        self.check({"7-zip": None, "2048": None, "gimp": None, "e": None, "": None})

    def test_dangerous_or_impossible_input_is_ignored(self):
        self.check(
            {
                "9**9**9**9": None,
                "1/0": None,
                "(-8)**0.5": None,
                "__import__('os')+1": None,
                "[1]*3+2": None,
                "(" * 110 + "1": None,
                "1+" * 5000 + "1": None,
            }
        )


if __name__ == "__main__":
    unittest.main()
