"""Tag numbers and value tables (follow ExifTool's Exif.pm / FujiFilm.pm)."""

EXIF_TAGS = {
    0x010F: "make", 0x0110: "model", 0x0112: "orientation", 0x0131: "software",
    0x0132: "datetime", 0x829A: "exposure_time", 0x829D: "f_number",
    0x8822: "exposure_program", 0x8827: "iso", 0x9003: "date_taken",
    0x9204: "exposure_comp", 0x9207: "metering_mode", 0x9209: "flash",
    0x920A: "focal_length", 0xA405: "focal_length_35mm", 0xA433: "lens_make",
    0xA434: "lens_model", 0xA002: "width", 0xA003: "height",
    0x927C: "_makernote", 0x8769: "_exif_ifd", 0x0201: "_thumb_offset", 0x0202: "_thumb_length",
}

FUJI_TAGS = {
    0x1001: "sharpness", 0x1002: "white_balance", 0x1003: "saturation",
    0x1004: "contrast", 0x100E: "noise_reduction", 0x1021: "focus_mode",
    0x1031: "picture_mode", 0x1047: "grain_roughness", 0x1048: "color_chrome",
    0x104C: "grain_size", 0x104E: "color_chrome_blue", 0x1050: "shutter_type",
    0x1101: "sequence_number", 0x1400: "dynamic_range", 0x1401: "film_mode",
    0x1402: "dynamic_range_setting", 0x1403: "development_dynamic_range",
    0x1431: "rating", 0x144A: "d_range_priority",
}

FILM_MODES = {
    0x000: "Provia", 0x100: "Studio Portrait", 0x110: "Studio Portrait Enhanced Saturation",
    0x120: "Astia", 0x130: "Studio Portrait Increased Sharpness", 0x200: "Velvia",
    0x300: "Studio Portrait Ex", 0x400: "Velvia", 0x500: "Pro Neg. Std",
    0x501: "Pro Neg. Hi", 0x600: "Classic Chrome", 0x700: "Eterna",
    0x800: "Classic Negative", 0x900: "Eterna Bleach Bypass",
    0xA00: "Nostalgic Neg", 0xB00: "Reala ACE",
}
# Monochrome looks are stored in the Saturation tag instead of FilmMode
MONO_MODES = {
    0x300: "Monochrome", 0x301: "Monochrome + R", 0x302: "Monochrome + Ye",
    0x303: "Monochrome + G", 0x310: "Sepia", 0x500: "Acros", 0x501: "Acros + R",
    0x502: "Acros + Ye", 0x503: "Acros + G",
}
EFFECT_LEVELS = {0: "Off", 32: "Weak", 64: "Strong"}
GRAIN_SIZES = {0: "Off", 16: "Small", 32: "Large"}
DR_DEVELOPMENT = {100: "DR100", 200: "DR200", 400: "DR400"}
SHUTTER_TYPES = {0: "Mechanical", 1: "Electronic", 2: "Electronic (long)", 3: "Electronic Front Curtain"}
WHITE_BALANCE = {
    0x0: "Auto", 0x1: "Auto (white priority)", 0x2: "Auto (ambience priority)",
    0x100: "Daylight", 0x200: "Cloudy", 0x300: "Daylight Fluorescent",
    0x301: "Day White Fluorescent", 0x302: "White Fluorescent",
    0x303: "Warm White Fluorescent", 0x304: "Living Room Warm White Fluorescent",
    0x400: "Incandescent", 0x500: "Flash", 0x600: "Underwater",
    0xF00: "Custom", 0xFF0: "Kelvin",
}
EXPOSURE_PROGRAMS = {1: "Manual", 2: "Program", 3: "Aperture priority", 4: "Shutter priority"}

# field -> value table, applied after reading
DECODERS = {
    "grain_roughness": EFFECT_LEVELS, "color_chrome": EFFECT_LEVELS,
    "color_chrome_blue": EFFECT_LEVELS, "grain_size": GRAIN_SIZES,
    "development_dynamic_range": DR_DEVELOPMENT, "shutter_type": SHUTTER_TYPES,
    "white_balance": WHITE_BALANCE, "exposure_program": EXPOSURE_PROGRAMS,
}
