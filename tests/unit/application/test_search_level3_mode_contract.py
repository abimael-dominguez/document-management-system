"""Cross-stack contract tests for Search Level 3 discovery modes."""

from __future__ import annotations

import re
import unittest
from pathlib import Path
from typing import get_args

from src.application.dtos.search_level3_dto import SearchLevel3Mode


ROOT_DIR = Path(__file__).resolve().parents[3]


class SearchLevel3ModeContractTest(unittest.TestCase):
    def test_frontend_api_union_matches_backend_modes(self) -> None:
        backend_modes = set(get_args(SearchLevel3Mode))
        types_source = (ROOT_DIR / "frontend" / "src" / "shared" / "api" / "types.ts").read_text()
        union_match = re.search(r"export type SynthesisMode =(?P<body>.*?);", types_source, re.S)

        self.assertIsNotNone(union_match)
        frontend_modes = set(re.findall(r'"([^"]+)"', union_match.group("body")))

        self.assertEqual(frontend_modes, backend_modes)

    def test_frontend_visible_options_match_backend_modes(self) -> None:
        backend_modes = set(get_args(SearchLevel3Mode))
        search_source = (ROOT_DIR / "frontend" / "src" / "domain" / "search.ts").read_text()
        options_match = re.search(
            r"export const synthesisModeOptions: SynthesisModeOption\[\] = \[(?P<body>.*?)\];",
            search_source,
            re.S,
        )

        self.assertIsNotNone(options_match)
        option_modes = set(re.findall(r'id:\s*"([^"]+)"', options_match.group("body")))

        self.assertEqual(option_modes, backend_modes)


if __name__ == "__main__":
    unittest.main()
