# ================================
# Name: 'a-matthew'/.github/actions/amatthew-build-cards/dashboard_generate.py
# Source: https://github.com/a-matthew/a-matthew
# SPDX-License-Identifier: AGPL-3.0-or-later
# Year: 2026
# Comments: Renders the profile dashboard - a grid of tiles - into one SVG per theme variant.
# Origin: https://bottosson.github.io/posts/oklab/ (the OKLab conversion constants in 'oklab_from_hex' and 'hex_from_oklab'; public domain).
# Verified: 10.12.26, every constant compared with the post.
# ================================

import argparse
import json
import math
from dataclasses import dataclass
from pathlib import Path
from xml.sax.saxutils import escape

# Secondary text is the foreground at 84 % opacity (the 'D6' alpha of the website themes), applied as an opacity so older renderers need no 8-digit hex support.
OPACITY_ACCENT = 0.84
FONT_FAMILY = "-apple-system, 'Segoe UI', Ubuntu, 'Helvetica Neue', Arial, sans-serif"


@dataclass(frozen=True)
class Theme:
    name: str
    background: str
    foreground: str
    accent: str
    colours: tuple[str, ...]
    chart_line: str
    chart_area: str


def channel_linear_calculate(value: float) -> float:
    return value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4


def channel_srgb_calculate(value: float) -> float:
    return 12.92 * value if value <= 0.0031308 else 1.055 * value ** (1 / 2.4) - 0.055


def oklab_from_hex(colour: str) -> tuple[float, float, float]:
    red, green, blue = (
        channel_linear_calculate(int(colour[index : index + 2], 16) / 255)
        for index in (1, 3, 5)
    )
    long = (0.4122214708 * red + 0.5363325363 * green + 0.0514459929 * blue) ** (1 / 3)
    medium = (0.2119034982 * red + 0.6806995451 * green + 0.1073969566 * blue) ** (1 / 3)
    short = (0.0883024619 * red + 0.2817188376 * green + 0.6299787005 * blue) ** (1 / 3)
    return (
        0.2104542553 * long + 0.7936177850 * medium - 0.0040720468 * short,
        1.9779984951 * long - 2.4285922050 * medium + 0.4505937099 * short,
        0.0259040371 * long + 0.7827717662 * medium - 0.8086757660 * short,
    )


def hex_from_oklab(lightness: float, a: float, b: float) -> str:
    long = (lightness + 0.3963377774 * a + 0.2158037573 * b) ** 3
    medium = (lightness - 0.1055613458 * a - 0.0638541728 * b) ** 3
    short = (lightness - 0.0894841775 * a - 1.2914855480 * b) ** 3
    channels = (
        4.0767416621 * long - 3.3077115913 * medium + 0.2309699292 * short,
        -1.2684380046 * long + 2.6097574011 * medium - 0.3413193965 * short,
        -0.0041960863 * long - 0.7034186147 * medium + 1.7076147010 * short,
    )
    return "#" + "".join(
        f"{round(max(0.0, min(1.0, channel_srgb_calculate(channel))) * 255):02X}"
        for channel in channels
    )


def colour_mix(colour: str, background: str, ratio: float) -> str:
    # Colours are mixed in OKLab, so equal ratios look like equal steps, unlike a mix in sRGB.
    colour_lab = oklab_from_hex(colour)
    background_lab = oklab_from_hex(background)
    return hex_from_oklab(
        *(
            channel_background + (channel_colour - channel_background) * ratio
            for channel_colour, channel_background in zip(colour_lab, background_lab)
        )
    )


def tone_calculate(foreground: str, accent: str, background: str, level: float) -> str:
    # Tones run from the foreground (0) through the accent (50) to the background (100), relative to the variant, so a tone keeps its role in both the light and the dark variant.
    if level <= 50:
        return colour_mix(accent, foreground, level / 50)
    return colour_mix(background, accent, (level - 50) / 50)


def themes_load(path: Path, theme_name: str) -> tuple[Theme, ...]:
    content = json.loads(path.read_text(encoding="utf-8"))
    if theme_name not in content["themes"]:
        raise ValueError(f"Unknown theme '{theme_name}'; available: {sorted(content['themes'])}.")
    base = content["base"]
    tones = content["tones"]
    themes = []
    # A theme names only its accent per variant; the base pair is shared, and every chart colour is a tone between them.
    for variant_name, accent in content["themes"][theme_name].items():
        foreground = base[variant_name]["foreground"]
        background = base[variant_name]["background"]
        themes.append(
            Theme(
                name=f"{theme_name}_{variant_name}",
                background=background,
                foreground=foreground,
                accent=accent,
                colours=tuple(
                    tone_calculate(foreground, accent, background, level)
                    for level in tones["ranks"]
                ),
                chart_line=tone_calculate(foreground, accent, background, tones["chart_line"]),
                chart_area=tone_calculate(foreground, accent, background, tones["chart_area"]),
            )
        )
    return tuple(themes)


@dataclass(frozen=True)
class Tile:
    card: str
    x: int
    y: int
    column_span: int
    row_span: int


@dataclass(frozen=True)
class Layout:
    columns: int
    cell_width: int
    cell_height: int
    gap: int
    tiles: tuple[Tile, ...]


@dataclass(frozen=True)
class Box:
    x: int
    y: int
    width: int
    height: int


# Each card lists the tile sizes (columns, rows) it is designed for; the layout may use only these.
CARD_SIZES: dict[str, set[tuple[int, int]]] = {
    "stats": {(2, 2)},
    "languages": {(1, 2)},
    "profile": {(3, 1)},
}
LANGUAGES_SHOWN = 5
TONE_HOURS_BUSY = 22
TONE_HOURS_QUIET = 82
# The rings run from 3 to 12 o'clock, leaving the top-right quarter open for their labels.
RING_ANGLE_START = math.pi / 2
RING_ANGLE_SPAN = 3 * math.pi / 2


def layout_load(path: Path) -> Layout:
    content = json.loads(path.read_text(encoding="utf-8"))
    tiles = tuple(
        Tile(
            card=tile["card"],
            x=tile["x"],
            y=tile["y"],
            column_span=tile["column_span"],
            row_span=tile["row_span"],
        )
        for tile in content["tiles"]
    )
    layout = Layout(
        columns=content["columns"],
        cell_width=content["cell_width"],
        cell_height=content["cell_height"],
        gap=content["gap"],
        tiles=tiles,
    )
    layout_validate(layout)
    return layout


def layout_validate(layout: Layout) -> None:
    for tile in layout.tiles:
        sizes = CARD_SIZES.get(tile.card)
        if sizes is None:
            raise ValueError(f"Unknown card '{tile.card}'.")
        if (tile.column_span, tile.row_span) not in sizes:
            raise ValueError(
                f"Card '{tile.card}' does not support the size "
                f"{tile.column_span}x{tile.row_span}; supported: {sorted(sizes)}."
            )
        if tile.x + tile.column_span > layout.columns:
            raise ValueError(f"Card '{tile.card}' exceeds the {layout.columns} columns.")


def tile_box_calculate(layout: Layout, tile: Tile) -> Box:
    return Box(
        x=tile.x * (layout.cell_width + layout.gap),
        y=tile.y * (layout.cell_height + layout.gap),
        width=tile.column_span * layout.cell_width + (tile.column_span - 1) * layout.gap,
        height=tile.row_span * layout.cell_height + (tile.row_span - 1) * layout.gap,
    )


def number_format(value: int) -> str:
    return f"{value:,}".replace(",", " ")


def coordinate_format(value: float) -> str:
    # Fixed rounding keeps the output byte-identical for identical data, so unchanged stats produce no new commit.
    return f"{value:.1f}".rstrip("0").rstrip(".")


def card_frame_render(box: Box, theme: Theme, title: str) -> str:
    return (
        f'<rect x="0.5" y="0.5" width="{box.width - 1}" height="{box.height - 1}" rx="6" '
        f'fill="{theme.background}" stroke="{theme.foreground}" stroke-opacity="0.25"/>'
        f'<text x="20" y="34" font-size="18" font-weight="600" fill="{theme.foreground}">'
        f"{escape(title)}</text>"
    )


def chart_area_render(
    values: list[int], labels: list[str], box: Box, theme: Theme
) -> str:
    maximum = max(values) or 1
    step = box.width / (len(values) - 1)
    points = [
        (box.x + index * step, box.y + box.height - value / maximum * box.height)
        for index, value in enumerate(values)
    ]
    line = " ".join(f"{coordinate_format(x)},{coordinate_format(y)}" for x, y in points)
    bottom = coordinate_format(box.y + box.height)
    area = (
        f"{coordinate_format(box.x)},{bottom} {line} "
        f"{coordinate_format(box.x + box.width)},{bottom}"
    )
    label_first, label_last = labels[0], labels[-1]
    return (
        f'<polygon points="{area}" fill="{theme.chart_area}"/>'
        f'<polyline points="{line}" fill="none" stroke="{theme.chart_line}" '
        f'stroke-width="1.5" stroke-linejoin="round"/>'
        f'<text x="{box.x}" y="{box.y + box.height + 14}" font-size="10" '
        f'fill="{theme.foreground}" fill-opacity="{OPACITY_ACCENT}">{escape(label_first)}</text>'
        f'<text x="{box.x + box.width}" y="{box.y + box.height + 14}" font-size="10" '
        f'text-anchor="end" fill="{theme.foreground}" fill-opacity="{OPACITY_ACCENT}">'
        f"{escape(label_last)}</text>"
    )


def card_stats_render(data: dict, theme: Theme, box: Box) -> str:
    stats = data["stats"]
    rows = (
        ("Stars", stats["stars"]),
        ("Commits", stats["commits"]),
        ("Pull Requests", stats["pull_requests"]),
        ("Issues", stats["issues"]),
        ("Contributed to", stats["contributed_to"]),
    )
    # The rows fill two columns, so the contribution graph gets the lower half of the tile.
    column_width = (box.width - 40) / 2
    texts = []
    for index, (label, value) in enumerate(rows):
        x = 20 + (index % 2) * column_width
        y = 62 + (index // 2) * 20
        texts.append(
            f'<text x="{coordinate_format(x)}" y="{y}" font-size="12" '
            f'fill="{theme.foreground}" fill-opacity="{OPACITY_ACCENT}">{escape(label)}</text>'
            f'<text x="{coordinate_format(x + column_width - 12)}" y="{y}" font-size="12" '
            f'font-weight="600" text-anchor="end" fill="{theme.foreground}">'
            f"{number_format(value)}</text>"
        )
    contributions = data["contributions_monthly"]
    chart = chart_area_render(
        values=[month["count"] for month in contributions],
        labels=[month["month"] for month in contributions],
        box=Box(x=20, y=box.height - 82, width=box.width - 40, height=56),
        theme=theme,
    )
    return card_frame_render(box, theme, "Stats") + "".join(texts) + chart


def point_polar_calculate(
    centre_x: float, centre_y: float, radius: float, angle: float
) -> tuple[str, str]:
    # Angles start at 12 o'clock and run clockwise, as on a clock face.
    x = centre_x + radius * math.sin(angle)
    y = centre_y - radius * math.cos(angle)
    return coordinate_format(x), coordinate_format(y)


def point_polar_format(
    centre_x: float, centre_y: float, radius: float, angle: float
) -> str:
    return ",".join(point_polar_calculate(centre_x, centre_y, radius, angle))


def ring_segment_render(
    centre_x: float,
    centre_y: float,
    radius_outer: float,
    radius_inner: float,
    angle_start: float,
    angle_end: float,
    colour: str,
    opacity: float,
    theme: Theme,
) -> str:
    flag_large = 1 if angle_end - angle_start > math.pi else 0
    radius_outer_text = coordinate_format(radius_outer)
    radius_inner_text = coordinate_format(radius_inner)
    path = (
        f"M{point_polar_format(centre_x, centre_y, radius_outer, angle_start)} "
        f"A{radius_outer_text},{radius_outer_text} 0 {flag_large} 1 "
        f"{point_polar_format(centre_x, centre_y, radius_outer, angle_end)} "
        f"L{point_polar_format(centre_x, centre_y, radius_inner, angle_end)} "
        f"A{radius_inner_text},{radius_inner_text} 0 {flag_large} 0 "
        f"{point_polar_format(centre_x, centre_y, radius_inner, angle_start)} Z"
    )
    # A thin stroke in the background colour separates neighbouring segments.
    return (
        f'<path d="{path}" fill="{colour}" fill-opacity="{opacity}" '
        f'stroke="{theme.background}" stroke-width="1"/>'
    )


def ring_render(
    shares: list[tuple[float, str, float]],
    centre_x: float,
    centre_y: float,
    radius_outer: float,
    radius_inner: float,
    theme: Theme,
) -> str:
    total = sum(share for share, _, _ in shares) or 1
    angle = RING_ANGLE_START
    segments = []
    for share, colour, opacity in shares:
        angle_end = angle + share / total * RING_ANGLE_SPAN
        if angle_end > angle:
            segments.append(
                ring_segment_render(
                    centre_x, centre_y, radius_outer, radius_inner,
                    angle, angle_end, colour, opacity, theme,
                )
            )
        angle = angle_end
    return "".join(segments)


def line_polar_render(
    centre_x: float,
    centre_y: float,
    radius_start: float,
    radius_end: float,
    angle: float,
    attributes: str,
) -> str:
    x1, y1 = point_polar_calculate(centre_x, centre_y, radius_start, angle)
    x2, y2 = point_polar_calculate(centre_x, centre_y, radius_end, angle)
    return f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" {attributes}/>'


def ring_marker_render(
    centre_x: float, centre_y: float, radius_outer: float, radius_inner: float, theme: Theme
) -> str:
    # The marker is one line across both rings at the halfway point of the dial; the centre value carries the number, so the marker needs no label.
    angle = RING_ANGLE_START + RING_ANGLE_SPAN / 2
    attributes = (
        f'stroke="{theme.foreground}" stroke-opacity="{OPACITY_ACCENT}" stroke-width="1.5"'
    )
    return line_polar_render(
        centre_x, centre_y, radius_inner - 3, radius_outer + 3, angle, attributes
    )


def ring_label_render(
    label: str, identifier: str, centre_x: float, centre_y: float, radius: float, theme: Theme
) -> str:
    # The label follows its ring through the open quarter, centred in it.
    radius_text = coordinate_format(radius)
    path = (
        f"M{point_polar_format(centre_x, centre_y, radius, 0.06)} "
        f"A{radius_text},{radius_text} 0 0 1 "
        f"{point_polar_format(centre_x, centre_y, radius, RING_ANGLE_START - 0.06)}"
    )
    return (
        f'<path id="{identifier}" d="{path}" fill="none"/>'
        f'<text font-size="10" font-weight="600" dominant-baseline="central" fill="{theme.foreground}" '
        f'fill-opacity="{OPACITY_ACCENT}"><textPath href="#{identifier}" startOffset="50%" text-anchor="middle">'
        f"{escape(label)}</textPath></text>"
    )


def card_languages_render(data: dict, theme: Theme, box: Box) -> str:
    languages = sorted(
        data["languages"], key=lambda language: (-language["repositories"], language["name"])
    )
    # The top languages are named, and every other one is merged into 'Other', the last legend entry, in the faded foreground colour.
    shown = languages[:LANGUAGES_SHOWN]
    others = languages[LANGUAGES_SHOWN:]
    entries = [
        (language["name"], colour, 1.0, language["repositories"], language["commits"])
        for language, colour in zip(shown, theme.colours)
    ]
    if others:
        entries.append(
            (
                "Other",
                theme.foreground,
                0.3,
                sum(language["repositories"] for language in others),
                sum(language["commits"] for language in others),
            )
        )

    centre_x = box.width / 2
    centre_y = 102
    # The outer ring shows the share of commits, the inner ring the share of repositories.
    rings = (
        ring_render(
            [(entry[4], entry[1], entry[2]) for entry in entries],
            centre_x, centre_y, 56, 42, theme,
        )
        + ring_render(
            [(entry[3], entry[1], entry[2]) for entry in entries],
            centre_x, centre_y, 39, 25, theme,
        )
        + ring_marker_render(centre_x, centre_y, 56, 25, theme)
        + ring_label_render("commits", "languages-ring-outer", centre_x, centre_y, 49, theme)
        + ring_label_render("repos", "languages-ring-inner", centre_x, centre_y, 32, theme)
    )
    # The centre names the language with the most commits and its share, as an anchor for reading the rings.
    leader = max(entries, key=lambda entry: entry[4])
    total_commits = sum(entry[4] for entry in entries) or 1
    rings += (
        f'<text x="{coordinate_format(centre_x)}" y="{centre_y + 1}" font-size="11" '
        f'font-weight="600" text-anchor="middle" fill="{theme.foreground}">'
        f"{round(leader[4] / total_commits * 100)} %</text>"
        f'<text x="{coordinate_format(centre_x)}" y="{centre_y + 10}" font-size="7" '
        f'text-anchor="middle" fill="{theme.foreground}" fill-opacity="{OPACITY_ACCENT}">'
        f"{escape(leader[0])}</text>"
    )

    rows = []
    rows_per_column = math.ceil(len(entries) / 2)
    column_width = (box.width - 28) / 2
    for index, (name, colour, opacity, _, _) in enumerate(entries):
        x = 14 + (index // rows_per_column) * column_width
        y = 178 + (index % rows_per_column) * 12
        rows.append(
            f'<circle cx="{coordinate_format(x + 3.5)}" cy="{y - 3.5}" r="3.5" '
            f'fill="{colour}" fill-opacity="{opacity}"/>'
            f'<text x="{coordinate_format(x + 11)}" y="{y}" font-size="9.5" '
            f'fill="{theme.foreground}">{escape(names_fit([name], column_width - 6))}</text>'
        )
    return card_frame_render(box, theme, "Languages") + rings + "".join(rows)


def names_fit(names: list[str], width: float) -> str:
    # Names are listed while they fit the width (estimated at 6 px per character), and the rest is counted as '+n', so a long list never runs into the chart.
    shown: list[str] = []
    for index, name in enumerate(names):
        rest = len(names) - index - 1
        candidate = ", ".join([*shown, name]) + (f" +{rest}" if rest else "")
        if shown and len(candidate) * 6 > width:
            break
        shown.append(name)
    hidden = len(names) - len(shown)
    suffix = f" +{hidden}" if hidden else ""
    text = ", ".join(shown)
    characters = int(width // 6) - len(suffix)
    if len(text) > characters:
        text = text[: characters - 1] + "…"
    return text + suffix


def card_profile_render(data: dict, theme: Theme, box: Box) -> str:
    profile = data["profile"]
    rows = (
        ("Organizations", names_fit(profile["organizations"], 110)),
        ("Joined GitHub", str(profile["joined"])),
        ("Location", names_fit([profile["location"]], 110) if profile["location"] else ""),
    )
    texts = []
    for index, (label, value) in enumerate(rows):
        y = 58 + index * 16
        texts.append(
            f'<text x="20" y="{y}" font-size="11" fill="{theme.foreground}" '
            f'fill-opacity="{OPACITY_ACCENT}">{escape(label)}</text>'
            f'<text x="110" y="{y}" font-size="11" font-weight="600" '
            f'fill="{theme.foreground}">{escape(value)}</text>'
        )

    hours = data["commits_hourly"]
    chart = Box(x=230, y=40, width=box.width - 250, height=40)
    maximum = max(hours) or 1
    slot = chart.width / len(hours)
    bars = [
        f'<text x="{chart.x}" y="30" font-size="10" fill="{theme.foreground}" '
        f'fill-opacity="{OPACITY_ACCENT}">Commits by hour ({escape(profile["time_zone"])})</text>'
    ]
    for hour, count in enumerate(hours):
        height = max(1.0, count / maximum * chart.height)
        # A busier hour is both taller and deeper in tone, so the tonal palette repeats what the height shows.
        level = TONE_HOURS_QUIET - count / maximum * (TONE_HOURS_QUIET - TONE_HOURS_BUSY)
        colour = tone_calculate(theme.foreground, theme.accent, theme.background, level)
        bars.append(
            f'<rect x="{coordinate_format(chart.x + hour * slot + 1)}" '
            f'y="{coordinate_format(chart.y + chart.height - height)}" '
            f'width="{coordinate_format(slot - 2)}" height="{coordinate_format(height)}" '
            f'rx="1" fill="{colour}"/>'
        )
    for hour in (0, 6, 12, 18, 23):
        bars.append(
            f'<text x="{coordinate_format(chart.x + hour * slot + slot / 2)}" '
            f'y="{chart.y + chart.height + 12}" font-size="9" text-anchor="middle" '
            f'fill="{theme.foreground}" fill-opacity="{OPACITY_ACCENT}">{hour}</text>'
        )
    return card_frame_render(box, theme, "Profile") + "".join(texts) + "".join(bars)


CARD_RENDERERS = {
    "stats": card_stats_render,
    "languages": card_languages_render,
    "profile": card_profile_render,
}


def dashboard_render(layout: Layout, data: dict, theme: Theme) -> str:
    width = layout.columns * layout.cell_width + (layout.columns - 1) * layout.gap
    rows = max(tile.y + tile.row_span for tile in layout.tiles)
    height = rows * layout.cell_height + (rows - 1) * layout.gap
    tiles = []
    for tile in layout.tiles:
        box = tile_box_calculate(layout, tile)
        content = CARD_RENDERERS[tile.card](data, theme, box)
        tiles.append(f'<g transform="translate({box.x},{box.y})">{content}</g>')
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" font-family="{FONT_FAMILY}">'
        + "".join(tiles)
        + "</svg>\n"
    )


def dashboard_generate() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--layout", type=Path, required=True)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--themes", type=Path, required=True)
    parser.add_argument("--theme", required=True)
    parser.add_argument("--output", type=Path, required=True)
    arguments = parser.parse_args()
    path_layout: Path = arguments.layout
    path_data: Path = arguments.data
    path_themes: Path = arguments.themes
    theme_name: str = arguments.theme
    path_output: Path = arguments.output

    layout = layout_load(path_layout)
    data = json.loads(path_data.read_text(encoding="utf-8"))
    themes = themes_load(path_themes, theme_name)
    path_output.mkdir(parents=True, exist_ok=True)
    for theme in themes:
        svg = dashboard_render(layout, data, theme)
        (path_output / f"dashboard_{theme.name}.svg").write_text(svg, encoding="utf-8")


if __name__ == "__main__":
    dashboard_generate()
