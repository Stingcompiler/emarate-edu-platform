"""The installed portal app's icons, cut from the logo chosen in the site settings.

The portal's web app manifest, its home-screen icon and its tab icon used to be fixed files, so
an installed app kept the old logo after the college changed it (owner, 2026-10-17). They now
point at `/api/public/portal-icon/<kind>.png`, which renders the current logo to each size; with
no logo set the built-in icons under /icons/ are used (the view redirects to them).
"""

from __future__ import annotations

from dataclasses import dataclass
from io import BytesIO

from django.core.cache import cache
from PIL import Image, ImageChops, ImageDraw, ImageOps


@dataclass(frozen=True)
class IconSpec:
    size: int
    # The share of the square the logo may fill. A maskable icon keeps to the inner safe zone:
    # launchers crop its edges into a circle or a squircle.
    fill: float
    # iOS and maskable icons cannot be transparent.
    opaque: bool
    # The portal's own file used while no logo is set.
    fallback: str
    # A notification badge: Android draws only its alpha, in one colour (an opaque logo became
    # a white square in the status bar — owner, 2026-11-05). White ink on transparent.
    monochrome: bool = False
    # The file type served (the route's extension must match it).
    format: str = "PNG"


ICONS: dict[str, IconSpec] = {
    "192": IconSpec(192, 0.92, False, "/icons/icon-192.png"),
    "512": IconSpec(512, 0.92, False, "/icons/icon-512.png"),
    "maskable-512": IconSpec(512, 0.64, True, "/icons/maskable-512.png"),
    "apple-touch": IconSpec(180, 0.84, True, "/icons/apple-touch-icon.png"),
    "badge": IconSpec(96, 0.9, False, "/icons/badge-96.png", monochrome=True),
    # The logo the portal's pages show, at most 64 px wide (twice that for sharp screens): the
    # original upload weighed 41 KB on the sign-in page, on 3G (review 2026-11-10, R92).
    "mark": IconSpec(128, 1.0, False, "/favicon.svg", format="WEBP"),
}

CACHE_SECONDS = 24 * 60 * 60


IMAGE_FORMATS = ("JPEG", "PNG", "WEBP", "GIF")


# A channel darker than this is the logo's drawing; anything paler is the paper it was scanned or
# exported on (and the faint watermarks such files carry).
INK = 220


def cut_out(source: Image.Image) -> Image.Image:
    """The logo without the paper around it (owner, 2026-12-02: «أصلح تصميم اللوقو»).

    A logo uploaded as a photo or a JPEG sits on a white rectangle: on the warm and dark modes it
    showed as a white box, and the college's file carries a faint watermark under its emblem.
    The drawing's box is kept, a little padded; a round emblem (no ink in the box's corners) is
    cut to its ellipse, anything else to a rounded rectangle — the paper inside stays, so the
    navy ink keeps its contrast on every mode. A logo with its own transparency is only trimmed.
    """
    logo = ImageOps.exif_transpose(source).convert("RGBA")
    alpha = logo.getchannel("A")
    if alpha.getextrema()[0] < 128:
        box = alpha.point(lambda a: 255 if a > 16 else 0).getbbox()
        return logo.crop(box) if box else logo
    red, green, blue, _ = logo.split()
    darkest = ImageChops.darker(ImageChops.darker(red, green), blue)
    ink = darkest.point(lambda v: 255 if v < INK else 0)
    box = ink.getbbox()
    if box is None:
        return logo
    pad = max(2, round(max(box[2] - box[0], box[3] - box[1]) * 0.01))
    box = (
        max(0, box[0] - pad),
        max(0, box[1] - pad),
        min(logo.width, box[2] + pad),
        min(logo.height, box[3] + pad),
    )
    logo, ink = logo.crop(box), ink.crop(box)
    width, height = logo.size
    # A circle leaves the corner squares of its box empty up to 14.6% of the side.
    k = max(1, round(min(width, height) * 0.1))
    corners = [(0, 0, k, k), (width - k, 0, width, k), (0, height - k, k, height)]
    corners.append((width - k, height - k, width, height))
    round_ = all(ink.crop(corner).getbbox() is None for corner in corners)
    big = Image.new("L", (width * 4, height * 4), 0)  # drawn at 4×: a smooth edge
    draw = ImageDraw.Draw(big)
    if round_:
        draw.ellipse((0, 0, width * 4 - 1, height * 4 - 1), fill=255)
    else:
        radius = round(min(width, height) * 4 * 0.12)
        draw.rounded_rectangle((0, 0, width * 4 - 1, height * 4 - 1), radius, fill=255)
    logo.putalpha(big.resize((width, height), Image.Resampling.LANCZOS))
    return logo


def render(source: Image.Image, spec: IconSpec) -> bytes:
    """The logo, contained in the icon's square (white behind it when it must be opaque)."""
    logo = cut_out(source)
    box = round(spec.size * spec.fill)
    logo = ImageOps.contain(logo, (box, box), Image.Resampling.LANCZOS)
    background = (255, 255, 255, 255) if spec.opaque else (0, 0, 0, 0)
    canvas = Image.new("RGBA", (spec.size, spec.size), background)
    canvas.alpha_composite(logo, ((spec.size - logo.width) // 2, (spec.size - logo.height) // 2))
    out = BytesIO()
    image = canvas.convert("RGB") if spec.opaque else canvas
    if spec.format == "WEBP":
        image.save(out, "WEBP", quality=85, method=6)
    else:
        image.save(out, "PNG", optimize=True)
    return out.getvalue()


def render_badge(source: Image.Image, spec: IconSpec) -> bytes:
    """The logo's drawing as white on transparent: the pixels that stand out from its main
    colour (dark lines on a light logo, light ones on a dark logo) are kept, the rest goes."""
    big = spec.size * 4  # worked at 4×, then scaled down for smooth edges
    # The whole logo, paper included: its main colour decides which lines are ink (a faint
    # watermark is paler than the threshold, so it never shows).
    logo = ImageOps.contain(
        ImageOps.exif_transpose(source).convert("RGBA"), (big, big), Image.Resampling.LANCZOS
    )
    light = logo.convert("L")
    solid = logo.getchannel("A").point(lambda a: 255 if a > 128 else 0)
    counts = light.histogram(mask=solid)
    total, seen, main = sum(counts), 0, 255
    for level, n in enumerate(counts):  # the median brightness of the logo's solid pixels
        seen += n
        if seen * 2 >= total:
            main = level
            break
    if main >= 128:
        ink = light.point(lambda v: 255 if v < main - 60 else 0)
    else:
        ink = light.point(lambda v: 255 if v > main + 60 else 0)
    ink = ImageChops.multiply(ink, solid)
    box = round(spec.size * spec.fill)
    ink = ImageOps.contain(ink, (box, box), Image.Resampling.LANCZOS)
    canvas = Image.new("RGBA", (spec.size, spec.size), (255, 255, 255, 0))
    white = Image.new("RGBA", ink.size, (255, 255, 255, 255))
    canvas.paste(white, ((spec.size - ink.width) // 2, (spec.size - ink.height) // 2), ink)
    out = BytesIO()
    canvas.save(out, "PNG", optimize=True)
    return out.getvalue()


def icon_png(logo, kind: str) -> bytes:
    """The PNG for `kind` from a MediaAsset logo; rendered once, then served from the cache.

    The cache key carries the asset's id and file name, so choosing another logo (or uploading a
    new file) is a new key at once, with nothing to invalidate.
    """
    spec = ICONS[kind]
    # v2: the logo is cut out of its paper (2026-12-02); the old renders are not reused.
    key = f"portal-icon:v2:{logo.pk}:{logo.file.name}:{kind}"
    png = cache.get(key)
    if png is None:
        # Only the image formats media accepts: never the plugin a file's bytes happen to fit.
        with logo.file.open("rb") as handle, Image.open(handle, formats=IMAGE_FORMATS) as image:
            png = render_badge(image, spec) if spec.monochrome else render(image, spec)
        cache.set(key, png, CACHE_SECONDS)
    return png
