import unittest
from unittest.mock import patch

from bs4 import BeautifulSoup
from gate_pyq_mcp.categorizer import categorize_question_record
from gate_pyq_mcp.parser import (
    classify_page_provenance,
    parse_html_to_questions,
)


class TestPageProvenance(unittest.TestCase):

    def test_structured_gate_title_on_trusted_domain(self):
        html = """
        <html><head>
            <title>GATE | CS | 2004 | Computer networks | Packet switching | Question 55</title>
        </head></html>
        """
        with patch.dict("os.environ", {"GATE_OFFICIAL_DOMAINS": "gate.example"}):
            result = classify_page_provenance(
                BeautifulSoup(html, "html.parser"),
                "https://gate.example/question/55",
            )

        self.assertEqual(result["exam"], "GATE")
        self.assertEqual(result["source_type"], "official_pyq")
        self.assertEqual(result["year"], 2004)

    def test_structured_gate_title_on_untrusted_domain(self):
        html = """
        <html><head>
            <title>GATE | CS | 2004 | Computer networks | Packet switching | Question 55</title>
        </head></html>
        """
        with patch.dict("os.environ", {"GATE_OFFICIAL_DOMAINS": "gate.example"}):
            result = classify_page_provenance(
                BeautifulSoup(html, "html.parser"),
                "https://gate.example.attacker.net/question/55",
            )

        self.assertIsNone(result["exam"])
        self.assertEqual(result["source_type"], "unverified_gate_source")
        self.assertIsNone(result["year"])
        
    def test_structured_gate_title_without_allowlist_is_unverified(self):
        html = """
        <html><head>
            <title>GATE | CS | 2004 | Computer networks | Packet switching | Question 55</title>
        </head></html>
        """

        with patch.dict("os.environ", {}, clear=True):
            result = classify_page_provenance(
                BeautifulSoup(html, "html.parser"),
                "https://gate.example/question/55",
            )

        self.assertIsNone(result["exam"])
        self.assertEqual(result["source_type"], "unverified_gate_source")
        self.assertIsNone(result["year"])

    def test_generic_java_quiz_is_not_gate(self):
        html = """
        <html><head>
            <title>Quiz about Java Interfaces</title>
            <meta name="description" content="Java Interfaces Quiz">
        </head></html>
        """
        result = classify_page_provenance(
            BeautifulSoup(html, "html.parser")
        )
        self.assertIsNone(result["exam"])
        self.assertEqual(result["source_type"], "general_practice")
        self.assertIsNone(result["year"])

    def test_gate_practice_page_is_not_official_pyq(self):
        html = """
        <html><head>
            <title>GATE Practice Questions</title>
        </head></html>
        """
        result = classify_page_provenance(
            BeautifulSoup(html, "html.parser")
        )
        self.assertIsNone(result["exam"])
        self.assertEqual(result["source_type"], "gate_practice")
        self.assertIsNone(result["year"])

    def test_provenance_survives_categorization(self):
        html = """
        <html>
        <head>
            <title>Quiz about Java Interfaces</title>
            <meta name="description" content="Java Interfaces Quiz">
        </head>
        <body>
            <div class="question">
                <p>Which keyword is used to implement an interface in Java?</p>
            </div>
        </body>
        </html>
        """
        parsed = parse_html_to_questions(
            html,
            "https://www.geeksforgeeks.org/quizzes/java-interfaces/",
            topic="interfaces",
            subject="Object-Oriented Programming",
        )

        self.assertTrue(parsed)

        result = categorize_question_record(
            parsed[0],
            1,
            subject="Object-Oriented Programming",
            topic="interfaces",
        )

        self.assertIsNone(result["exam"])
        self.assertEqual(result["source_type"], "general_practice")
        self.assertIsNone(result["year"])

    def test_next_data_path_assigns_provenance(self):
        html = """
        <html>
        <head>
            <title>Quiz about Java Interfaces</title>
        </head>
        <body>
            <script id="__NEXT_DATA__" type="application/json">
            {
                "props": {
                    "pageProps": {
                        "quizData": {
                            "results": [
                                {
                                    "question": "Which keyword is used to implement an interface in Java?",
                                    "answers": [
                                        {"answer": "extends", "correct": false},
                                        {"answer": "implements", "correct": true}
                                    ]
                                }
                            ]
                        }
                    }
                }
            }
            </script>
        </body>
        </html>
        """

        parsed = parse_html_to_questions(
            html,
            "https://example.com/java-interfaces",
            topic="interfaces",
            subject="Object-Oriented Programming",
        )

        self.assertTrue(parsed)
        self.assertIsNone(parsed[0]["exam"])
        self.assertEqual(parsed[0]["source_type"], "general_practice")
        self.assertIsNone(parsed[0]["year"])

if __name__ == "__main__":
    unittest.main()
