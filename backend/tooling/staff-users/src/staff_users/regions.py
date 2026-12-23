"""The Regions a user can have: one US state, DC, or one US territory."""

# USPS codes, the form Claims and NFIP records use for a state.
_STATES = (
    "AL AK AZ AR CA CO CT DE FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT "
    "NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY"
)
_TERRITORIES = "AS GU MP PR VI"

REGIONS = frozenset({*_STATES.split(), "DC", *_TERRITORIES.split()})
