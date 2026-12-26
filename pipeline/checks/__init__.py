"""Checks a new dataset has to pass, and what they share."""

KEY = ("level", "ssyk_code", "county_code", "sex", "year")
EXPECTED_LEVELS = {"SSYK1", "SSYK2", "SSYK3", "SSYK4"}
EXPECTED_COUNTIES = 21
EXPECTED_SEXES = 2
# SSYK1 group 0 (armed forces) has no DAIOE scores, so it is legitimately null.
# Every other major group must have a finite score; a null here means NaN scores
# are propagating through the aggregation again.
GUARD_METRIC = "daioe_allapps_wavg"
