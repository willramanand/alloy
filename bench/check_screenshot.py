"""Enterprise IDE screenshot integrity & visual QA checker (stdlib-only PNG decoder).

Validates:
- Valid PNG signature, IHDR/IDAT/IEND chunk structure, and CRC32 checksums.
- Supported 8-bit RGB (color_type=2) or RGBA (color_type=6) non-interlaced image.
- Minimum dimensions (default 1280x720).
- Rejects solid black, solid white, magenta sentinel frames, and low-entropy blank frames.
- Checks distinct UI color regions (background, surface, syntax/text contrast, accent/status).
- Includes `--self-test` covering black, white, magenta, undersized, corrupt CRC, and valid multi-region IDE PNG.
"""
from __future__ import annotations

import argparse
import collections
import json
import math
import pathlib
import struct
import sys
import tempfile
import zlib

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def _paeth(a: int, b: int, c: int) -> int:
    p = a + b - c
    pa = abs(p - a)
    pb = abs(p - b)
    pc = abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    if pb <= pc:
        return b
    return c


def decode_png(data: bytes) -> tuple[int, int, int, bytes]:
    """Decodes a PNG into (width, height, bpp, raw_rgb_or_rgba_bytes)."""
    if len(data) < 8 or data[:8] != PNG_SIGNATURE:
        raise ValueError("invalid PNG signature")

    pos = 8
    width = height = bit_depth = color_type = interlace = 0
    saw_ihdr = False
    saw_iend = False
    idat_parts: list[bytes] = []

    while pos + 8 <= len(data):
        length, ctype = struct.unpack(">I4s", data[pos : pos + 8])
        pos += 8
        if pos + length + 4 > len(data):
            raise ValueError(f"truncated chunk {ctype!r}")
        payload = data[pos : pos + length]
        pos += length
        (stored_crc,) = struct.unpack(">I", data[pos : pos + 4])
        pos += 4

        calc_crc = zlib.crc32(ctype + payload) & 0xFFFFFFFF
        if calc_crc != stored_crc:
            raise ValueError(f"CRC mismatch in chunk {ctype!r}: stored={stored_crc:#x} calc={calc_crc:#x}")

        if ctype == b"IHDR":
            if length != 13:
                raise ValueError("invalid IHDR length")
            width, height, bit_depth, color_type, comp, filt, interlace = struct.unpack(">IIBBBBB", payload)
            if comp != 0 or filt != 0:
                raise ValueError("unsupported PNG compression/filter method")
            if interlace != 0:
                raise ValueError("interlaced PNG not supported")
            if bit_depth != 8 or color_type not in (2, 6):
                raise ValueError(f"unsupported PNG format: bit_depth={bit_depth} color_type={color_type}")
            saw_ihdr = True
        elif ctype == b"IDAT":
            idat_parts.append(payload)
        elif ctype == b"IEND":
            saw_iend = True
            break

    if not saw_ihdr:
        raise ValueError("missing IHDR chunk")
    if not saw_iend:
        raise ValueError("missing IEND chunk")
    if not idat_parts:
        raise ValueError("missing IDAT chunks")

    bpp = 3 if color_type == 2 else 4
    stride = width * bpp
    raw = zlib.decompress(b"".join(idat_parts))
    expected = height * (1 + stride)
    if len(raw) != expected:
        raise ValueError(f"unexpected decompressed size: got={len(raw)} expected={expected}")

    out = bytearray(height * stride)
    prev = bytearray(stride)
    rpos = 0
    for y in range(height):
        ftype = raw[rpos]
        rpos += 1
        row = bytearray(raw[rpos : rpos + stride])
        rpos += stride
        if ftype == 1:  # Sub
            for i in range(bpp, stride):
                row[i] = (row[i] + row[i - bpp]) & 0xFF
        elif ftype == 2:  # Up
            for i in range(stride):
                row[i] = (row[i] + prev[i]) & 0xFF
        elif ftype == 3:  # Average
            for i in range(stride):
                left = row[i - bpp] if i >= bpp else 0
                up = prev[i]
                row[i] = (row[i] + ((left + up) >> 1)) & 0xFF
        elif ftype == 4:  # Paeth
            for i in range(stride):
                left = row[i - bpp] if i >= bpp else 0
                up = prev[i]
                ul = prev[i - bpp] if i >= bpp else 0
                row[i] = (row[i] + _paeth(left, up, ul)) & 0xFF
        elif ftype != 0:
            raise ValueError(f"invalid scanline filter {ftype}")
        out[y * stride : (y + 1) * stride] = row
        prev = row

    return width, height, bpp, bytes(out)


def analyze_image(width: int, height: int, bpp: int, pixels: bytes, min_w: int, min_h: int, theme: str = "auto") -> dict:
    errors: list[str] = []
    if width < min_w or height < min_h:
        errors.append(f"dimensions {width}x{height} below minimum {min_w}x{min_h}")

    # Deterministic strided sampling (max ~25,000 samples) for fast, exact region & entropy metrics.
    step_x = max(1, width // 160)
    step_y = max(1, height // 120)
    stride = width * bpp

    sampled = 0
    black_cnt = 0
    white_cnt = 0
    magenta_cnt = 0
    accent_or_syntax_cnt = 0
    vivid_chroma_cnt = 0
    bg_cnt = 0
    surface_cnt = 0
    light_bg_cnt = 0
    dark_text_cnt = 0
    lum_sum = 0.0
    color_counts: collections.Counter[tuple[int, int, int]] = collections.Counter()
    lum_hist: collections.Counter[int] = collections.Counter()

    for y in range(0, height, step_y):
        row_off = y * stride
        for x in range(0, width, step_x):
            idx = row_off + x * bpp
            r = pixels[idx]
            g = pixels[idx + 1]
            b = pixels[idx + 2]
            sampled += 1

            lum = 0.2126 * r + 0.7152 * g + 0.0722 * b
            lum_sum += lum
            lum_hist[int(lum) >> 3] += 1  # 32 luminance bins
            color_counts[(r >> 3, g >> 3, b >> 3)] += 1  # 5-bit quantized RGB

            if r <= 8 and g <= 8 and b <= 8:
                black_cnt += 1
            if r >= 247 and g >= 247 and b >= 247:
                white_cnt += 1
            if r >= 200 and g <= 40 and b >= 200:
                magenta_cnt += 1

            # Region heuristics for dark/light IDE chrome vs vivid syntax/accent/breakpoint tokens.
            chroma = max(r, g, b) - min(r, g, b)
            if 18 <= lum <= 45 and chroma <= 16:
                bg_cnt += 1
            elif 45 < lum <= 85 and chroma <= 20:
                surface_cnt += 1
            if lum >= 200 and chroma <= 24:
                light_bg_cnt += 1
            if lum <= 110:
                dark_text_cnt += 1
            if chroma >= 45:
                vivid_chroma_cnt += 1
            if chroma >= 45 or lum >= 150:
                accent_or_syntax_cnt += 1

    entropy = 0.0
    for c in color_counts.values():
        p = c / sampled
        if p > 0:
            entropy -= p * math.log2(p)

    black_frac = black_cnt / sampled
    white_frac = white_cnt / sampled
    magenta_frac = magenta_cnt / sampled
    mean_lum = lum_sum / sampled
    distinct_colors = len(color_counts)

    if black_frac >= 0.98:
        errors.append(f"frame appears solid black ({black_frac:.1%})")
    if white_frac >= 0.98:
        errors.append(f"frame appears solid white ({white_frac:.1%})")
    if magenta_frac >= 0.05:
        errors.append(f"frame contains magenta sentinel pixels ({magenta_frac:.1%})")
    if entropy < 0.75:
        errors.append(f"pixel entropy too low ({entropy:.3f} < 0.75); blank/flat frame")
    if distinct_colors < 4:
        errors.append(f"too few distinct UI colors ({distinct_colors} < 4)")

    if theme == "light":
        has_bg_or_light = mean_lum >= 160.0 and (light_bg_cnt / sampled) >= 0.25
        has_surface = distinct_colors >= 6 and (dark_text_cnt / sampled) >= 0.005
        has_accent_or_syntax = (vivid_chroma_cnt / sampled) >= 0.005
        if not has_bg_or_light:
            errors.append(f"light theme frame lacks bright background (mean_lum={mean_lum:.1f}, light_bg={light_bg_cnt / sampled:.1%})")
        if not (has_surface and has_accent_or_syntax):
            errors.append(
                f"light theme missing contrast/syntax regions (dark_text={dark_text_cnt / sampled:.3%}, vivid_chroma={vivid_chroma_cnt / sampled:.3%})"
            )
    elif theme == "dark":
        has_bg_or_light = (bg_cnt / sampled) >= 0.05 and mean_lum < 160.0
        has_surface = (surface_cnt / sampled) >= 0.02 or distinct_colors >= 6
        has_accent_or_syntax = (accent_or_syntax_cnt / sampled) >= 0.005
        if not (has_bg_or_light and has_surface and has_accent_or_syntax):
            errors.append(
                f"dark theme missing distinct regions (mean_lum={mean_lum:.1f}, bg_ok={has_bg_or_light}, surface_ok={has_surface}, accent_syntax_ok={has_accent_or_syntax})"
            )
    else:
        has_bg_or_light = (bg_cnt / sampled) >= 0.05 or mean_lum >= 160.0
        has_surface = (surface_cnt / sampled) >= 0.02 or distinct_colors >= 6
        has_accent_or_syntax = (accent_or_syntax_cnt / sampled) >= 0.005
        if not (has_bg_or_light and has_surface and has_accent_or_syntax):
            errors.append(
                f"missing distinct IDE regions (bg_ok={has_bg_or_light}, surface_ok={has_surface}, accent_syntax_ok={has_accent_or_syntax})"
            )

    return {
        "status": "PASS" if not errors else "FAIL",
        "theme": theme,
        "width": width,
        "height": height,
        "channels": bpp,
        "sampled_pixels": sampled,
        "entropy_bits": round(entropy, 4),
        "distinct_quantized_colors": distinct_colors,
        "mean_luminance": round(mean_lum, 2),
        "fractions": {
            "black": round(black_frac, 4),
            "white": round(white_frac, 4),
            "magenta": round(magenta_frac, 4),
            "dark_bg": round(bg_cnt / sampled, 4),
            "light_bg": round(light_bg_cnt / sampled, 4),
            "dark_text": round(dark_text_cnt / sampled, 4),
            "tool_surface": round(surface_cnt / sampled, 4),
            "vivid_chroma": round(vivid_chroma_cnt / sampled, 4),
            "accent_or_syntax": round(accent_or_syntax_cnt / sampled, 4),
        },
        "errors": errors,
    }


def _png_chunk(ctype: bytes, payload: bytes) -> bytes:
    crc = zlib.crc32(ctype + payload) & 0xFFFFFFFF
    return struct.pack(">I", len(payload)) + ctype + payload + struct.pack(">I", crc)


def encode_rgba_png(width: int, height: int, rgba: bytes) -> bytes:
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    raw = bytearray()
    stride = width * 4
    for y in range(height):
        raw.append(0)
        raw.extend(rgba[y * stride : (y + 1) * stride])
    idat = zlib.compress(bytes(raw), level=1)
    return PNG_SIGNATURE + _png_chunk(b"IHDR", ihdr) + _png_chunk(b"IDAT", idat) + _png_chunk(b"IEND", b"")


def _solid_rgba(w: int, h: int, r: int, g: int, b: int) -> bytes:
    return bytes([r, g, b, 255]) * (w * h)


def _ide_mock_rgba(w: int, h: int) -> bytes:
    """Synthetic multi-region Darcula IDE frame solely for negative/positive checker self-test."""
    row_bg = bytearray(bytes([0x1E, 0x1F, 0x22, 255]) * w)
    out = bytearray(row_bg * h)
    stride = w * 4

    def fill_rect(x0: int, y0: int, x1: int, y1: int, r: int, g: int, b: int) -> None:
        seg = bytes([r, g, b, 255]) * (x1 - x0)
        for y in range(y0, y1):
            base = y * stride + x0 * 4
            out[base : base + len(seg)] = seg

    fill_rect(0, 0, w, 40, 0x2B, 0x2D, 0x30)          # top toolbar
    fill_rect(0, 40, 260, h, 0x2B, 0x2D, 0x30)        # left tool window
    fill_rect(260, 40, w, 72, 0x39, 0x3B, 0x40)       # elevated tab bar
    fill_rect(260, 72, 316, h, 0x1E, 0x1F, 0x22)      # gutter
    fill_rect(260, h - 180, w, h, 0x2B, 0x2D, 0x30)   # bottom panel
    fill_rect(278, 120, 294, 136, 0xF7, 0x54, 0x64)   # red breakpoint
    fill_rect(900, 8, 990, 32, 0x35, 0x74, 0xF0)      # accent Run button
    # Syntax token bars
    for row_i, col in enumerate([(0xCF, 0x8E, 0x6D), (0x56, 0xA8, 0xF5), (0x6A, 0xAB, 0x73), (0x2A, 0xAC, 0xB8), (0xC7, 0x7D, 0xBB)]):
        y = 100 + row_i * 40
        fill_rect(340, y, 620, y + 14, *col)
        fill_rect(640, y, 860, y + 14, 0xBC, 0xBE, 0xC4)
    return bytes(out)


def _ide_light_mock_rgba(w: int, h: int) -> bytes:
    """Synthetic multi-region Enterprise Light IDE frame solely for checker self-test."""
    row_bg = bytearray(bytes([0xFF, 0xFF, 0xFF, 255]) * w)
    out = bytearray(row_bg * h)
    stride = w * 4

    def fill_rect(x0: int, y0: int, x1: int, y1: int, r: int, g: int, b: int) -> None:
        seg = bytes([r, g, b, 255]) * (x1 - x0)
        for y in range(y0, y1):
            base = y * stride + x0 * 4
            out[base : base + len(seg)] = seg

    fill_rect(0, 0, w, 40, 0xF7, 0xF8, 0xFA)          # light top toolbar
    fill_rect(0, 40, 260, h, 0xF2, 0xF3, 0xF5)        # light left tool window
    fill_rect(260, 40, w, 72, 0xEB, 0xED, 0xF0)       # elevated tab bar
    fill_rect(260, h - 180, w, h, 0xF2, 0xF3, 0xF5)   # bottom panel
    fill_rect(900, 8, 990, 32, 0x35, 0x74, 0xF0)      # accent Run button
    # Dark text + vivid syntax tokens
    for row_i, col in enumerate([(0x00, 0x33, 0xB3), (0x06, 0x7D, 0x17), (0x17, 0x50, 0xEB), (0x87, 0x10, 0x94)]):
        y = 100 + row_i * 40
        fill_rect(340, y, 620, y + 16, *col)
        fill_rect(640, y, 860, y + 16, 0x20, 0x23, 0x2A)
    return bytes(out)


def run_self_test() -> int:
    with tempfile.TemporaryDirectory() as td:
        root = pathlib.Path(td)

        # 1. Solid black rejected
        b_w, b_h, b_c, b_px = decode_png(encode_rgba_png(1280, 720, _solid_rgba(1280, 720, 0, 0, 0)))
        assert analyze_image(b_w, b_h, b_c, b_px, 1280, 720)["status"] == "FAIL"

        # 2. Solid white rejected
        w_w, w_h, w_c, w_px = decode_png(encode_rgba_png(1280, 720, _solid_rgba(1280, 720, 255, 255, 255)))
        assert analyze_image(w_w, w_h, w_c, w_px, 1280, 720)["status"] == "FAIL"

        # 3. Magenta sentinel rejected
        m_w, m_h, m_c, m_px = decode_png(encode_rgba_png(1280, 720, _solid_rgba(1280, 720, 255, 0, 255)))
        res_m = analyze_image(m_w, m_h, m_c, m_px, 1280, 720)
        assert res_m["status"] == "FAIL" and any("magenta" in e for e in res_m["errors"])

        # 4. Undersized rejected
        s_w, s_h, s_c, s_px = decode_png(encode_rgba_png(640, 480, _ide_mock_rgba(640, 480)))
        res_s = analyze_image(s_w, s_h, s_c, s_px, 1280, 720)
        assert res_s["status"] == "FAIL" and any("below minimum" in e for e in res_s["errors"])

        # 5. Corrupt CRC rejected
        good_bytes = encode_rgba_png(1280, 720, _ide_mock_rgba(1280, 720))
        bad_bytes = bytearray(good_bytes)
        bad_bytes[16] ^= 0xFF
        try:
            decode_png(bytes(bad_bytes))
            raise AssertionError("expected CRC failure")
        except ValueError:
            pass

        # 6. Valid multi-region Darcula IDE PNG passes
        good_path = root / "valid_ide.png"
        good_path.write_bytes(good_bytes)
        g_w, g_h, g_c, g_px = decode_png(good_path.read_bytes())
        res_g = analyze_image(g_w, g_h, g_c, g_px, 1280, 720, theme="dark")
        assert res_g["status"] == "PASS", f"valid IDE PNG failed: {res_g}"

        # 7. Valid multi-region Enterprise Light IDE PNG passes (and dark PNG fails --theme light)
        light_bytes = encode_rgba_png(1280, 720, _ide_light_mock_rgba(1280, 720))
        l_w, l_h, l_c, l_px = decode_png(light_bytes)
        res_l = analyze_image(l_w, l_h, l_c, l_px, 1280, 720, theme="light")
        assert res_l["status"] == "PASS", f"valid light IDE PNG failed: {res_l}"
        assert analyze_image(g_w, g_h, g_c, g_px, 1280, 720, theme="light")["status"] == "FAIL"

        # 8. Light IDE PNG MUST fail --theme dark
        res_ld = analyze_image(l_w, l_h, l_c, l_px, 1280, 720, theme="dark")
        assert res_ld["status"] == "FAIL" and any("dark theme" in e for e in res_ld["errors"]), f"light PNG passed dark: {res_ld}"

        # 9. Monochrome light-gray + dark-gray multi-region frame (zero vivid chroma) MUST fail --theme light
        mono_w, mono_h = 1280, 720
        mono_bg = bytearray(bytes([0xF5, 0xF5, 0xF5, 255]) * (mono_w * mono_h))
        for y in range(0, 60):
            mono_bg[y * mono_w * 4 : (y + 1) * mono_w * 4] = bytes([0xD8, 0xD8, 0xD8, 255]) * mono_w
        for y in range(100, 140):
            mono_bg[y * mono_w * 4 : (y + 1) * mono_w * 4] = bytes([0x22, 0x22, 0x22, 255]) * mono_w
        for y in range(160, 200):
            mono_bg[y * mono_w * 4 : (y + 1) * mono_w * 4] = bytes([0x66, 0x66, 0x66, 255]) * mono_w
        for y in range(220, 260):
            mono_bg[y * mono_w * 4 : (y + 1) * mono_w * 4] = bytes([0x99, 0x99, 0x99, 255]) * mono_w
        for y in range(280, 320):
            mono_bg[y * mono_w * 4 : (y + 1) * mono_w * 4] = bytes([0xBB, 0xBB, 0xBB, 255]) * mono_w
        for y in range(340, 380):
            mono_bg[y * mono_w * 4 : (y + 1) * mono_w * 4] = bytes([0x44, 0x44, 0x44, 255]) * mono_w
        mw, mh, mc, mpx = decode_png(encode_rgba_png(mono_w, mono_h, bytes(mono_bg)))
        res_mono = analyze_image(mw, mh, mc, mpx, 1280, 720, theme="light")
        assert res_mono["status"] == "FAIL" and any("vivid_chroma" in e for e in res_mono["errors"]), f"mono passed light: {res_mono}"

    print(json.dumps({"status": "PASS", "self_test_cases": 9, "sample_valid_metrics": res_g, "sample_light_metrics": res_l}, indent=2))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("image", nargs="?", help="Path to PNG screenshot to inspect")
    ap.add_argument("--min-width", type=int, default=1280)
    ap.add_argument("--min-height", type=int, default=720)
    ap.add_argument("--theme", choices=["auto", "dark", "light"], default="auto")
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args()

    if args.self_test:
        return run_self_test()
    if not args.image:
        ap.error("image path required unless --self-test is passed")

    path = pathlib.Path(args.image)
    if not path.is_file():
        print(json.dumps({"status": "FAIL", "errors": [f"file not found: {path}"]}))
        return 1
    try:
        w, h, bpp, px = decode_png(path.read_bytes())
    except Exception as exc:
        print(json.dumps({"status": "FAIL", "errors": [f"decode failed: {exc}"]}))
        return 1
    report = analyze_image(w, h, bpp, px, args.min_width, args.min_height, theme=args.theme)
    report["path"] = path.name
    print(json.dumps(report, indent=2))
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
