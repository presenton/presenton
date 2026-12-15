from utils.schema_utils import (
    clamp_strings_to_schema_max_length,
    remove_string_length_limits,
    truncate_text_on_word_boundary,
)


SCHEMA = {
    "type": "object",
    "properties": {
        "maxLength": {"type": "string", "maxLength": 5},
        "items": {
            "type": "array",
            "items": {"$ref": "#/$defs/card"},
            "minItems": 1,
        },
        "maybe": {"anyOf": [{"type": "null"}, {"type": "string", "maxLength": 9}]},
    },
    "required": ["maxLength", "items", "maybe"],
    "$defs": {
        "card": {
            "type": "object",
            "properties": {"text": {"type": "string", "minLength": 2, "maxLength": 12}},
        }
    },
}


def test_remove_string_length_limits_keeps_field_names_and_other_keywords():
    stripped = remove_string_length_limits(SCHEMA)

    assert "maxLength" in stripped["properties"]  # a field called maxLength survives
    assert "maxLength" not in stripped["properties"]["maxLength"]
    assert stripped["properties"]["items"]["minItems"] == 1
    assert stripped["$defs"]["card"]["properties"]["text"] == {"type": "string"}
    assert stripped["properties"]["maybe"]["anyOf"][1] == {"type": "string"}
    assert SCHEMA["$defs"]["card"]["properties"]["text"]["maxLength"] == 12


def test_clamp_follows_refs_arrays_and_any_of():
    value = {
        "maxLength": "abcdefgh",
        "items": [{"text": "Wind turbines offshore"}, {"text": "Short"}],
        "maybe": "Battery storage",
    }

    clamped = clamp_strings_to_schema_max_length(value, SCHEMA)

    assert clamped["maxLength"] == "abcde"
    assert clamped["items"] == [{"text": "Wind"}, {"text": "Short"}]
    assert clamped["maybe"] == "Battery"
    assert clamp_strings_to_schema_max_length({"maybe": None}, SCHEMA) == {"maybe": None}


def test_truncate_text_on_word_boundary():
    assert truncate_text_on_word_boundary("and Future Roadmap", 15) == "and Future"
    assert truncate_text_on_word_boundary("fits", 10) == "fits"
    assert truncate_text_on_word_boundary("Supercalifragilistic", 5) == "Super"
    assert truncate_text_on_word_boundary("one, two three", 9) == "one, two"
    assert truncate_text_on_word_boundary("anything", 0) == ""


def test_strip_code_fence_markers_keeps_code_lines():
    from utils.schema_utils import strip_code_fence_markers

    text = (
        "Define the **output grain** first.\n\n```sql\nSELECT customer_id,\n"
        "       SUM(amount) AS revenue\nFROM orders;\n```\n\nThen validate."
    )

    cleaned = strip_code_fence_markers({"body": text, "items": [{"t": "```"}], "n": 3})

    assert "```" not in cleaned["body"]
    assert "SELECT customer_id," in cleaned["body"]
    assert "       SUM(amount) AS revenue" in cleaned["body"]
    assert cleaned["body"].endswith("Then validate.")
    assert cleaned["items"] == [{"t": ""}]
    assert cleaned["n"] == 3
    assert strip_code_fence_markers("Use `inline` code") == "Use `inline` code"


def test_drop_repeated_table_header_rows():
    from utils.schema_utils import drop_repeated_table_header_rows

    content = {
        "title": "City Bike Stats",
        "card": {
            "table": {
                "columns": ["City", "Population", "Bike-lane km"],
                "rows": [
                    [" city ", "**Population**", "Bike-lane  KM"],
                    ["Amsterdam", "0.9 million", "767"],
                ],
            }
        },
        "other": {"columns": ["A", "B"], "rows": [["A", "B"]]},
    }

    cleaned = drop_repeated_table_header_rows(content)

    assert cleaned["card"]["table"]["rows"] == [["Amsterdam", "0.9 million", "767"]]
    assert cleaned["title"] == "City Bike Stats"
    # A table whose only row equals the header is left alone rather than emptied.
    assert cleaned["other"]["rows"] == [["A", "B"]]
    assert drop_repeated_table_header_rows(
        {"columns": ["City", "Share"], "rows": [["Paris", "11%"], ["City", "Share"]]}
    )["rows"] == [["Paris", "11%"], ["City", "Share"]]
