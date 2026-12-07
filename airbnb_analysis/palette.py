"""Colors shared by every report, whichever library draws the chart."""

# Chart chrome and ink: recessive grid and axes so the data carries the page.
SURFACE = "#ffffff"
INK = "#191919"
INK_SECONDARY = "#666666"
GRIDLINE = "#e7e7e7"
BASELINE = "#c2c2c2"
CONTEXT = "#d4d4d4"

# Categorical slots (fixed order, colorblind-validated): blue, orange.
BLUE = "#257de0"
ORANGE = "#f47230"

# Single-hue sequential ramp for magnitude (light -> dark blue).
BLUE_RAMP = (
    "#cce3fd", "#b6d5f8", "#9dc8f7", "#84b9f3", "#6aabf1", "#519ced", "#338ced",
    "#257de0", "#2370cd", "#1b64be", "#1757ac", "#0f4a96", "#0e3d7e",
)

# Categorical slots in fixed order (validated: adjacent CVD ΔE >= 11.8).
# The lighter slots sit below 3:1 on white, so charts using them carry labels.
CATEGORICAL = ("#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac")

# Each room type and borough keeps one color in every chart, whatever its rank.
ROOM_TYPE_COLORS = {
    "entire home/apt": CATEGORICAL[0],
    "private room": CATEGORICAL[1],
    "shared room": CATEGORICAL[2],
    "hotel room": CATEGORICAL[3],
}
BOROUGH_COLORS = {
    "bronx": CATEGORICAL[0],
    "brooklyn": CATEGORICAL[1],
    "manhattan": CATEGORICAL[2],
    "queens": CATEGORICAL[3],
    "staten island": CATEGORICAL[4],
}
MISSING_COLOR = "#9c9c9c"

# Diverging blue (cheaper) <-> red (pricier) with a neutral gray midpoint.
DIVERGING = ("#1757ac", "#84b9f3", "#efefef", "#f29a9a", "#c7282b")
# Four price bands for small dots: no gray midpoint, which vanishes on white.
PRICE_BANDS = ("#1757ac", "#84b9f3", "#f29a9a", "#c7282b")


def entity_color(colors: dict[str, str], value: object) -> str:
    """The fixed color for a room type or borough; gray if it is unknown."""
    return colors.get(str(value).strip().lower(), MISSING_COLOR)


def with_alpha(hex_color: str, alpha: float) -> str:
    """A hex color as an rgba() string with the given opacity."""
    red, green, blue = (int(hex_color[i:i + 2], 16) for i in (1, 3, 5))
    return f"rgba({red}, {green}, {blue}, {alpha})"
