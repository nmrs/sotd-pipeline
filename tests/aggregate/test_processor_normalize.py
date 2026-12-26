"""Tests that normalize_fields leaves its input records untouched.

Survey #28(b): normalize_fields did a shallow record.copy() and then
stripped values inside the shared nested "matched" dicts in place, so
the caller's records came back mutated. Harmless on the monthly path
today (records are freshly loaded per month), but a trap for any reuse
of shared/cached records, e.g. the annual engine's cached enriched
records.
"""

import copy

from sotd.aggregate.processor import normalize_fields


class TestNormalizeFieldsDoesNotMutateInput:
    def test_input_records_unchanged(self):
        records = [
            {
                "id": "abc123",
                "author": " alice ",
                "razor": {"matched": {"brand": " Rockwell ", "model": " 6S "}},
                "blade": {"matched": {"brand": " Feather ", "model": " Hi-Stainless "}},
                "soap": {"matched": None},
            },
            {
                "id": "def456",
                "author": "bob",
                "razor": {"matched": {"brand": "Merkur", "model": "34C"}},
            },
        ]
        before = copy.deepcopy(records)

        normalized = normalize_fields(records)

        # Output is normalized...
        assert normalized[0]["author"] == "alice"
        assert normalized[0]["razor"]["matched"]["brand"] == "Rockwell"
        assert normalized[0]["razor"]["matched"]["model"] == "6S"
        assert normalized[0]["blade"]["matched"]["brand"] == "Feather"
        # ...and the input records are byte-for-byte untouched.
        assert records == before

    def test_output_shares_no_nested_dicts_with_input(self):
        records = [
            {"author": "user1", "razor": {"matched": {"brand": " Test "}}},
        ]
        normalized = normalize_fields(records)

        assert normalized[0] is not records[0]
        assert normalized[0]["razor"] is not records[0]["razor"]
        assert normalized[0]["razor"]["matched"] is not records[0]["razor"]["matched"]

    def test_fields_without_matched_key_untouched(self):
        # A product field with no "matched" key, and a None matched, stay
        # legitimate and are left alone (guard: the fix must not crash or
        # invent a matched dict for them).
        records = [
            {"author": "user1", "razor": {"extracted": " Rockwell "}, "soap": {"matched": None}},
        ]
        before = copy.deepcopy(records)

        normalized = normalize_fields(records)

        assert normalized[0]["razor"] == {"extracted": " Rockwell "}
        assert normalized[0]["soap"] == {"matched": None}
        assert records == before
