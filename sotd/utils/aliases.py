# Base aliases for soap field
SOAP_BASE_ALIASES = ["soap", "lather"]

# Post aliases that can be combined with soap
SOAP_POST_ALIASES = ["post", "aftershave", "a/s", "as", "splash"]

# Generate all combinations of base + post aliases
SOAP_COMBINED_ALIASES = []
for base in SOAP_BASE_ALIASES:
    for post in SOAP_POST_ALIASES:
        SOAP_COMBINED_ALIASES.append(f"{base} & {post}")

# Generate shaving + base aliases
SOAP_SHAVING_ALIASES = [f"shaving {base}" for base in SOAP_BASE_ALIASES]

FIELD_ALIASES = {
    "razor": ["razor", "straight razor"],
    "blade": ["blade"],
    "brush": ["brush", "shaving brush"],
    "soap": SOAP_COMBINED_ALIASES + SOAP_SHAVING_ALIASES + SOAP_BASE_ALIASES,
    # "pre-shave": ["pre-shave", "prep"],
    # "post-shave": ["post-shave"],
    # "fragrance": ["fragrance", "scent", "edp"],
}

# Labels that mark the start of a new SOTD field, including non-extracted
# ones (e.g. Post Shave). Single source of truth shared by the line-start
# detector (extract/comment.py) and the same-line stop lookahead
# (extract/fields.py), so the two agree on what counts as a field marker.
# Sorted longest-first so multi-word labels win over their prefixes in
# regex alternation.
FIELD_MARKER_ALIASES = sorted(
    {
        *(alias for aliases in FIELD_ALIASES.values() for alias in aliases),
        "pre-shave",
        "presave",
        "preshave",
        "prep",
        "post shave",
        "post-shave",
        "aftershave",
        "fragrance",
        "scent",
        "edp",
    },
    key=len,
    reverse=True,
)
