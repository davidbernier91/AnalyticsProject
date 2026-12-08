"""Colors shared by every report, whichever library draws the chart."""

# Airbnb brand colors: Rausch (coral), Babu (teal), Arches (orange), Hof and
# Foggy (text grays). Every chart color below is built from these.
RAUSCH = "#ff5a5f"
BABU = "#00a699"
BABU_DARK = "#008489"
ARCHES = "#fc642d"
HOF = "#484848"
FOGGY = "#767676"

# Chart chrome and ink: recessive grid and axes so the data carries the page.
SURFACE = "#ffffff"
INK = HOF
INK_SECONDARY = FOGGY
GRIDLINE = "#ebebeb"
BASELINE = "#c4c4c4"
CONTEXT = "#d8d8d8"

# Main data color and the contrasting color for reference lines (averages, fits).
PRIMARY = RAUSCH
ACCENT = BABU_DARK

# Single-hue sequential ramp for magnitude (light -> dark Rausch), interpolated
# in OKLab; PRIMARY sits at index 7. Validated: monotone lightness, one hue.
SEQUENTIAL_RAMP = (
    "#ffe8e8", "#ffd6d4", "#ffc3c0", "#ffb0ad", "#ff9c99", "#ff8886", "#ff7273",
    "#ff5a5f", "#e74d52", "#cf4045", "#b73438", "#a0272c", "#8a1a20",
)
# Rausch dark enough for link and tab text on white (WCAG >= 4.5:1).
TEXT_ACCENT = SEQUENTIAL_RAMP[10]

# Categorical slots in fixed order: Rausch, Babu, amber, plum, Arches.
# Validated: lightness band, chroma floor, adjacent CVD ΔE >= 11.0. The amber
# sits below 3:1 on white, so charts using it carry labels.
CATEGORICAL = (RAUSCH, BABU, "#e6a000", "#9b3b8a", ARCHES)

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

# Diverging teal (cheaper) <-> Rausch red (pricier) with a neutral gray midpoint.
DIVERGING = ("#00777a", "#7fd0c8", "#efefef", "#ffa9ab", "#c4262c")
# Four price bands for small dots: no gray midpoint, which vanishes on white;
# every step clears 2.5:1 against the surface.
PRICE_BANDS = ("#00777a", "#4fb3aa", "#f77b7f", "#c4262c")


def entity_color(colors: dict[str, str], value: object) -> str:
    """The fixed color for a room type or borough; gray if it is unknown."""
    return colors.get(str(value).strip().lower(), MISSING_COLOR)


def with_alpha(hex_color: str, alpha: float) -> str:
    """A hex color as an rgba() string with the given opacity."""
    red, green, blue = (int(hex_color[i:i + 2], 16) for i in (1, 3, 5))
    return f"rgba({red}, {green}, {blue}, {alpha})"
