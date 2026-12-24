"""Tests for FOFA query tokenisation and static validation."""

from __future__ import annotations

import unittest

from app.knowledge import NONCONVERTIBLE, canonical_answers
from app.validator import ValidationError, extract_fields, validate_query


class ValidatorTests(unittest.TestCase):
    def test_all_canonical_convertible_queries_parse(self) -> None:
        validated = 0
        for row in canonical_answers():
            if row["查询语句"] == NONCONVERTIBLE:
                continue
            fields = validate_query(row["查询语句"])
            self.assertTrue(fields, row["题号"])
            validated += 1
        self.assertEqual(validated, 95)

    def test_field_extraction(self) -> None:
        fields = extract_fields(
            'country="NL" && (cloud_name="Amazon-EC2" || cloud_name="Amazon-S3")'
        )
        self.assertEqual(fields, ["country", "cloud_name"])
        self.assertEqual(extract_fields(NONCONVERTIBLE), [])

    def test_escaped_strings(self) -> None:
        fields = validate_query('body="\\"exception\\": \\"Symfony\\\\Component\\""')
        self.assertEqual(fields, ["body"])
        fields = validate_query('body="class=\\"container\\""')
        self.assertEqual(fields, ["body"])
        fields = validate_query('header="Etag: \\"6aa522a3-493\\"" && header="Content-Length: 1171"')
        self.assertEqual(fields, ["header", "header"])

    def test_invalid_syntax(self) -> None:
        bad = [
            "",
            'port="80" &&',
            '(country="CN" && port="80"',
            'body="unterminated',
            'made_up_field="x"',
            'is_domain="true"',
            'is_domain!=true',
            'app!"x"',
            'port="70001"',
            'ip="1.2.3.4.5"',
            'ip="999.1.1.1"',
            'port="abc"',
        ]
        for query in bad:
            with self.subTest(query=query):
                with self.assertRaises(ValidationError):
                    validate_query(query)

    def test_valid_edge_cases(self) -> None:
        self.assertEqual(validate_query('port="65535"'), ["port"])
        self.assertEqual(validate_query('port="0"'), ["port"])
        self.assertEqual(validate_query('ip="47.96.0.1"'), ["ip"])
        self.assertEqual(validate_query('ip="13.0.0.0/8"'), ["ip"])
        self.assertEqual(validate_query("is_domain=true"), ["is_domain"])
        self.assertEqual(validate_query("cert.is_expired=false"), ["cert.is_expired"])
        self.assertEqual(validate_query('((title="a"))'), ["title"])
        self.assertEqual(validate_query('cert.issuer.org!="Let\'s Encrypt"'), ["cert.issuer.org"])


if __name__ == "__main__":
    unittest.main()
