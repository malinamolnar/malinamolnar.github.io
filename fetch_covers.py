#!/usr/bin/env python3
"""Download a cover image for every book in books.csv.

Run it from your project root:   python3 fetch_covers.py
It looks each book up on Goodreads (title + first author) and falls back to
Open Library if Goodreads has nothing. Images are saved as covers/<slug>.jpg,
where <slug> is the same name used by the book pages (book/<slug>.html).

Re-running skips covers you already have, so it is safe to run again after
adding books. Check covers/_report.csv afterwards: it lists which source was
used and which title was matched, so you can spot wrong matches.

Options:  --limit 5   only try the first 5 missing covers (good for a test)
          --force     download again even if the file exists
          --no-fallback  do not use Open Library
Optional: pip install pillow   (shrinks images to 400px wide, ~10x smaller)
"""
import argparse, csv, html, io, json, os, random, re, sys, time
import unicodedata, urllib.error, urllib.parse, urllib.request

UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/124.0 Safari/537.36")
try:
    from PIL import Image
except ImportError:
    Image = None


def slugify(s):  # must stay identical to slugify() in books.html
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")[:60] or "book"


def get(url, binary=False, tries=3):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9"})
            with urllib.request.urlopen(req, timeout=20) as r:
                data = r.read()
                return data if binary else data.decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            if e.code in (429, 503):          # rate limited: wait and retry
                time.sleep(10 * (i + 1))
                continue
            return None
        except Exception:
            time.sleep(3)
    return None


def first_author(author):
    return re.split(r",|;| and | & ", author)[0].strip()


def from_goodreads(title, author):
    q = urllib.parse.quote_plus(f"{title} {first_author(author)}".strip())
    page = get(f"https://www.goodreads.com/search?q={q}")
    if not page:
        return None, ""
    for tag in re.findall(r"<img[^>]+>", page):
        if "gr-assets.com" in tag and "/books/" in tag and "nophoto" not in tag:
            src = re.search(r'src="([^"]+)"', tag)
            alt = re.search(r'alt="([^"]*)"', tag)
            if src:
                # drop the size suffix (e.g. ._SY75_) to get the full-size cover
                url = re.sub(r"(\._[A-Z]+\d+_)+(?=\.\w+$)", "", src.group(1))
                return url, html.unescape(alt.group(1)) if alt else ""
    return None, ""


def from_openlibrary(title, author):
    params = {"title": title, "limit": 5, "fields": "title,cover_i"}
    if author:
        params["author"] = first_author(author)
    raw = get("https://openlibrary.org/search.json?" + urllib.parse.urlencode(params))
    try:
        for d in json.loads(raw or "{}").get("docs", []):
            if d.get("cover_i"):
                return f"https://covers.openlibrary.org/b/id/{d['cover_i']}-L.jpg", d.get("title", "")
    except ValueError:
        pass
    return None, ""


def save_image(data, path):
    if not data or len(data) < 2000 or not (data[:2] == b"\xff\xd8" or data[:4] == b"\x89PNG"):
        return False                          # not a real image (e.g. a 1px placeholder)
    if Image:
        img = Image.open(io.BytesIO(data)).convert("RGB")
        img.thumbnail((400, 600))
        img.save(path, "JPEG", quality=85)
    else:
        with open(path, "wb") as f:
            f.write(data)
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", default="books.csv")
    ap.add_argument("--out", default="covers")
    ap.add_argument("--delay", type=float, default=2.0, help="seconds between requests")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--no-fallback", action="store_true")
    a = ap.parse_args()

    with open(a.csv, encoding="utf-8-sig", newline="") as f:
        rows = [r for r in csv.DictReader(f) if (r.get("Name") or "").strip()]
    os.makedirs(a.out, exist_ok=True)

    seen, books = {}, []
    for r in rows:                            # same duplicate numbering as books.html
        s = slugify(r["Name"])
        seen[s] = seen.get(s, 0) + 1
        books.append((s if seen[s] == 1 else f"{s}-{seen[s]}", r["Name"].strip(), (r.get("Author") or "").strip()))

    report = os.path.join(a.out, "_report.csv")
    log = []
    done = tried = 0
    try:
        for n, (slug, title, author) in enumerate(books, 1):
            path = os.path.join(a.out, slug + ".jpg")
            if os.path.exists(path) and not a.force:
                continue
            if a.limit and tried >= a.limit:
                break
            tried += 1
            source, url, matched = "", None, ""
            for name, fn in (("goodreads", from_goodreads), ("openlibrary", from_openlibrary)):
                if name == "openlibrary" and a.no_fallback:
                    break
                url, matched = fn(title, author)
                time.sleep(a.delay + random.random())
                if url and save_image(get(url, binary=True), path):
                    source = name
                    break
                url = None
            status = "ok" if source else "NOT FOUND"
            done += bool(source)
            print(f"[{n}/{len(books)}] {title[:50]:50} {status} {source}")
            log.append([slug, title, author, source, matched, status])
    except KeyboardInterrupt:
        print("\nStopped early. Run again to continue where you left off.")
    finally:
        new = not os.path.exists(report)
        with open(report, "a", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            if new:
                w.writerow(["slug", "title", "author", "source", "matched_title", "status"])
            w.writerows(log)
    print(f"\nDone: {done} new covers saved in '{a.out}/'. Missing ones show a text tile on the page.")


if __name__ == "__main__":
    main()
