"""Aggregate one stream of incremental vehicle counts into local 15-minute bins."""
import argparse
import csv
from datetime import datetime, timedelta
from pathlib import Path
import re
from xml.sax.saxutils import escape

STEP = timedelta(minutes=15)


def collect(file):
    reader = csv.DictReader(file, strict=True)
    headers = reader.fieldnames or []
    required = ("timestamp", "count")
    if not set(required) <= set(headers):
        raise ValueError("CSV must contain timestamp and count columns.")
    repeated = [name for name in required if headers.count(name) > 1]
    if repeated:
        raise ValueError(f"Duplicate required CSV columns: {', '.join(repeated)}. Keep only one of each.")
    seen, totals, problems = {}, {}, []
    for row in reader:
        line = reader.line_num
        if None in row:
            raise ValueError(f"CSV record ending at line {line} has more fields than its header; check for stray delimiters.")
        source = (row.get("timestamp") or "").strip()
        value = (row.get("count") or "").strip()
        try:
            stamp = datetime.fromisoformat(source)
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}(?::\d{2})?", source):
                raise ValueError
        except ValueError:
            problems.append((line, "invalid_timestamp", source, value))
            continue
        if not re.fullmatch(r"[0-9]+", value):
            problems.append((line, "invalid_count", source, value))
            continue
        count = int(value)
        if stamp in seen:
            old, old_line = seen[stamp]
            if old != count:
                raise ValueError(f"Conflicting counts for {source} at lines {old_line} and {line}; resolve before aggregating.")
            problems.append((line, "duplicate_ignored", source, value))
            continue
        seen[stamp] = count, line
        start = stamp.replace(minute=stamp.minute // 15 * 15, second=0, microsecond=0)
        total, observations = totals.get(start, (0, 0))
        totals[start] = (total + count, observations + 1)
    if not totals:
        return [], problems
    start, end = min(totals), max(totals)
    bins = (end - start) // STEP + 1
    if bins > 35_136:
        raise ValueError("More than 366 days of bins; split the input into smaller files.")
    out = []
    for offset in range(bins):
        current = start + offset * STEP
        total, n = totals.get(current, (None, 0))
        out.append((current, total, n))
    return out, problems


def chart(rows):
    max_count = max((c for _, c, _ in rows if c is not None), default=0)
    # Keep SVG lightweight; plot a continuous window around the highest observed bin.
    peak_index = next((i for i, (_, c, _) in enumerate(rows) if c == max_count), 0)
    start = max(0, min(peak_index - 48, len(rows) - 96))
    shown = rows[start:start + 96]
    x, y, width, height = 72, 64, 850, 240
    slot = width / max(1, len(shown))
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 960 370" role="img" aria-label="Vehicle counts per 15 minutes">',
           '<rect width="960" height="370" fill="white"/>',
           '<text x="72" y="31" font-size="20" font-family="sans-serif">Vehicles per 15 minutes (observed counts)</text>']
    for tick in sorted({0, max_count // 2, max_count}):
        ty = y + height - height * tick / max(1, max_count)
        svg.extend([f'<path d="M{x} {ty} H{x+width}" stroke="#cbd5e1"/>',
                    f'<text x="63" y="{ty+4}" text-anchor="end" font-size="11">{tick}</text>'])
    for i, (stamp, count, _) in enumerate(shown):
        px = x + i * slot
        if count is None:
            svg.append(f'<rect x="{px:.2f}" y="{y}" width="{slot:.2f}" height="{height}" fill="#e2e8f0"><title>{escape(str(stamp))}: no observations</title></rect>')
        else:
            h = max(2.0, height * count / max(1, max_count))
            color = "#075985" if start + i == peak_index else "#38a1bc"
            svg.append(f'<rect x="{px:.2f}" y="{y+height-h:.2f}" width="{slot*.8:.2f}" height="{h:.2f}" fill="{color}"><title>{escape(str(stamp))}: {count}</title></rect>')
    if shown:
        for px, row, align in [(x, shown[0], "start"), (x + width, shown[-1], "end")]:
            svg.append(f'<text x="{px}" y="324" text-anchor="{align}" font-size="12">{row[0]:%Y-%m-%d %H:%M}</text>')
    svg.append('<text x="72" y="350" font-size="12">Gray = no observations. For long inputs, the chart shows up to 96 bins around the peak.</text></svg>')
    return "\n".join(svg)


def write_csv(path, header, rows):
    with path.open("w", newline="", encoding="utf-8-sig") as file:
        writer = csv.writer(file)
        writer.writerow(header)
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    parser.add_argument("--out", type=Path, default=Path("output"))
    args = parser.parse_args()
    try:
        with args.csv.open(encoding="utf-8-sig", newline="") as source:
            rows, problems = collect(source)
        if not rows:
            raise ValueError("No valid observations; verify the file and column formats.")
        # Keep the source intact even if its filename matches an output name.
        for name in ("summary.csv", "quality.csv", "peak.svg"):
            if (args.out / name).resolve() == args.csv.resolve():
                raise ValueError("Input and output paths overlap; choose another output folder.")
    except (OSError, ValueError, csv.Error) as exc:
        detail = f"Invalid CSV format: {exc}" if isinstance(exc, csv.Error) else str(exc)
        parser.exit(2, f"Error: {detail}\nNo new reports were written. Existing files in the output folder are unchanged.\n")

    try:
        args.out.mkdir(parents=True, exist_ok=True)
        write_csv(args.out / "summary.csv", ["bin_start", "bin_end_exclusive", "observed_count", "observations", "status"],
                  ((s.isoformat(sep=" "), (s + STEP).isoformat(sep=" "), c, n,
                    "unobserved" if c is None else "observed") for s, c, n in rows))
        # Raw invalid strings may be unsafe formulas in a spreadsheet. Export issue type and line only.
        write_csv(args.out / "quality.csv", ["line", "issue"], ((line, kind) for line, kind, _, _ in problems))
        (args.out / "peak.svg").write_text(chart(rows), encoding="utf-8")
        peak, count, _ = max((r for r in rows if r[1] is not None), key=lambda r: r[1])
        print(f"Peak: {peak:%Y-%m-%d %H:%M} ({count} observed vehicles). Quality issues: {len(problems)}.")
    except (OSError, ValueError, csv.Error) as exc:
        parser.exit(2, f"Error: {exc}\nReport writing did not complete. Do not use these outputs as a complete set.\n")


if __name__ == "__main__":
    main()
