import unittest

from helpdesk import classify_ticket


class TestClassifier(unittest.TestCase):
    def test_password_ticket(self):
        result = classify_ticket("I forgot my password and cannot log in")
        self.assertEqual(result.category, "Password / Account")
        self.assertFalse(result.route_to_human)

    def test_network_critical(self):
        result = classify_ticket("The office Wi-Fi is down and nobody can work")
        self.assertEqual(result.category, "Network")
        self.assertEqual(result.priority, "Critical")

    def test_security_routes_to_human(self):
        result = classify_ticket("I received a phishing email with a suspicious link")
        self.assertEqual(result.category, "Security")
        self.assertTrue(result.route_to_human)

    def test_unknown_routes_to_human(self):
        result = classify_ticket("Something strange happened earlier")
        self.assertEqual(result.category, "Other")
        self.assertTrue(result.route_to_human)

    def test_empty_ticket_rejected(self):
        with self.assertRaises(ValueError):
            classify_ticket("   ")

    def test_result_is_explainable(self):
        result = classify_ticket("Outlook mailbox is not updating in Microsoft 365")
        self.assertEqual(result.category, "Microsoft 365")
        self.assertTrue(result.matched_keywords)
        self.assertTrue(result.suggested_resolution)


if __name__ == "__main__":
    unittest.main()
