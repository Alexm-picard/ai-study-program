# vulture whitelist — symbols that appear unused but are required by frameworks.
# Run: python -m vulture api/ services/ workers/ models/ whitelist_vulture.py --min-confidence 80

# Pydantic @field_validator and @model_validator methods require `cls` as first arg.
_.parse_allowed_origins  # noqa: F821
_.cls  # noqa: F821
