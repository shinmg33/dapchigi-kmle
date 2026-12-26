"""Verify the public written-exam theory mirror and stage only declared release files."""
import argparse
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import shutil
import tempfile


BOOKS = {"circulation", *(f"book-{n}" for n in range(53,73) if n != 62)}
BODY = re.compile(r"theories/([a-z0-9-]+)/([1-9][0-9]*)(?:-([a-f0-9]{16}))?\.js")
MEDIA = re.compile(r"media/([a-f0-9]{24})\.(png|webp|jpg|jpeg|gif|mp4|webm)")
HASH = re.compile(r"[0-9a-f]{16}")
SHA = re.compile(r"[0-9a-f]{64}")
BASE_FILES = {"library.json", "index.html", ".nojekyll"}
LIMIT = 1_000_000_000


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, f"Duplicate JSON member: {key}")
        result[key] = value
    return result


def json_value(data):
    return json.loads(data,object_pairs_hook=unique_pairs)


def file_at(root,name):
    # Callers supply only canonical paths permitted by the release schema.
    candidate = root / name
    require(candidate.resolve() == candidate and candidate.is_file(), f"Missing or linked file: {name}")
    return candidate


def inspect_names(assets):
    keys = set()
    for name, digest in assets.items():
        require(isinstance(digest,str) and HASH.fullmatch(digest), f"Invalid digest: {name}")
        media, body = MEDIA.fullmatch(name), BODY.fullmatch(name)
        if body:
            book, tid, suffix = body.groups()
            require(book in BOOKS and (not suffix or suffix == digest), f"Invalid theory path: {name}")
            keys.add(f"{book}/{tid}")
        else:
            require(media and media[1].startswith(digest), f"Invalid public asset path: {name}")
    return keys


class BodyLinks(HTMLParser):
    def __init__(self):
        super().__init__()
        self.media, self.theories = set(), set()

    def handle_starttag(self,tag,attrs):
        require(tag in {"p","div","span","strong","em","u","s","mark","sub","sup","br","hr","h2","h3","h4",
                        "table","thead","tbody","tr","td","th","a","img","video","ul","ol","li","blockquote"},
                f"Unexpected element in theory: {tag}")
        attributes = dict(attrs)
        require(len(attributes) == len(attrs) and set(attributes) <= {"style","href","class","target","rel","src","alt",
                "loading","controls","preload","colspan","rowspan","data-indent","data-align"}, "Unexpected theory attribute")
        if tag in ("img","video"):
            src = attributes.get("src") or ""
            name = src.removeprefix("__KMLE_BASE__")
            require(src != name and MEDIA.fullmatch(name), "Theory references a non-library media file")
            self.media.add(name)
        else:
            require("src" not in attributes, "Unexpected source in theory body")
        if "href" in attributes:
            href = attributes["href"] or ""
            require(tag == "a" and re.match(r"^(https?://|#|\?id=)",href,re.I), "Invalid theory link")
            if href.startswith("?id="):
                self.theories.add(href[4:])


def read_body(file,key):
    prefix = 'globalThis.DAPCHIGI_THEORY_CONTENT ??= {}; globalThis.DAPCHIGI_THEORY_CONTENT[' + json.dumps(key) + '] = '
    text = file.read_text(encoding="utf8").strip()
    require(text.startswith(prefix) and text.endswith(";"), f"Invalid theory script: {key}")
    payload = json_value(text[len(prefix):-1])
    require(isinstance(payload,dict) and set(payload) == {"key","html"} and payload["key"] == key
            and isinstance(payload["html"],str), f"Invalid theory payload: {key}")
    links = BodyLinks()
    links.feed(payload["html"])
    links.close()
    return links


def check_catalog(manifest,index,provenance,body_links,sizes):
    require(set(index) == {"version","base","books","entries","assets"} and index["base"] == "../dapchigi-kmle/",
            "Unexpected catalog structure or reader URL")
    version = sha(json.dumps({**index,"version":""},ensure_ascii=False,sort_keys=True).encode())[:16]
    require(version == index["version"] == manifest["version"], "Catalog version does not match its content")
    require(index["assets"] == manifest["assets"], "Catalog assets differ from active inventory")
    entries, books = index["entries"], index["books"]
    require(len(entries) == manifest["theories"] and len(books) == manifest["books"], "Catalog counts disagree")
    require({b["id"] for b in books} == BOOKS, "Book list mismatch")
    memberships, seen_chapters = {}, set()
    for book in books:
        require(set(book)=={"id","title","chapters"} and book["title"].strip(), "Invalid catalog book")
        for chapter in book["chapters"]:
            cid = chapter["id"]
            require(set(chapter)=={"id","title","theories"} and re.fullmatch(r"[0-9]+",cid) and chapter["title"].strip()
                    and (book["id"],cid) not in seen_chapters, "Invalid or duplicate chapter")
            seen_chapters.add((book["id"],cid))
            for key in chapter["theories"]:
                require(key in entries and entries[key]["book"]==book["id"] and cid not in memberships.setdefault(key,set()),
                        f"Invalid chapter membership: {key}")
                memberships[key].add(cid)
    require(set(provenance)=={"repository","authorizedOn","scope","sources"} and
            provenance["repository"]=="https://github.com/shinmg33/KMLE-dictionary"
            and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}",provenance["authorizedOn"])
            and provenance["scope"]=="KMLE written-exam theory only; no problems, solutions, or CPX/OSCE"
            and provenance["sources"].keys()==entries.keys(),
            "Theory/source provenance mismatch")
    require(set(memberships)==set(entries), "Chapter membership is incomplete")
    used = set()
    for key, entry in entries.items():
        require(set(entry)=={"title","book","chapters","file","files","bytes","headings"} and entry["title"].strip(),
                f"Invalid theory metadata: {key}")
        script = entry["file"]
        match = BODY.fullmatch(script)
        require(match and f"{match[1]}/{match[2]}"==key and entry["book"]==match[1] and
                set(entry["chapters"])==memberships[key] and script in manifest["assets"], f"Wrong catalog body: {key}")
        refs = body_links[script]
        files = set(entry["files"])
        require(len(files)==len(entry["files"]) and files==refs.media|{script} and files <= manifest["assets"].keys()
                and sum(sizes[f] for f in files)==entry["bytes"], f"Wrong catalog assets or size: {key}")
        source = provenance["sources"][key]
        require(set(source)=={"sha256","internalLinks"} and SHA.fullmatch(source["sha256"]) and
                refs.theories==set(source["internalLinks"]) and refs.theories <= entries.keys(), f"Invalid source proof: {key}")
        used.update(files)
    require(used==manifest["assets"].keys(), "Unreferenced active file in catalog")


def package(root,output,limit=LIMIT):
    root, output = root.resolve(), output.absolute()
    require(not output.exists() and output.resolve()!=root, "Use a new, empty output location")
    base = file_at(root,"library.json")
    require(base.stat().st_size < limit, "Manifest exceeds Pages budget")
    manifest = json_value(base.read_bytes())
    common = {"version","books","theories","assets"}
    modern = "schemaVersion" in manifest
    version = manifest["version"]
    require(isinstance(version,str) and HASH.fullmatch(version) and manifest["books"]==len(BOOKS) and
            type(manifest["theories"]) is int and manifest["theories"]>0,"Invalid public library descriptor")
    assets = manifest["assets"]
    keys = inspect_names(assets)
    active_scripts = [name for name in assets if BODY.fullmatch(name)]
    require(len(keys)==len(active_scripts)==manifest["theories"] and {k.split('/')[0] for k in keys}==BOOKS,
            "Active file and book/theory counts disagree")
    require(len({k.split('/')[1] for k in keys})==len(keys),"Theory ID reused across books")
    retained, names = {}, BASE_FILES | assets.keys()
    if modern:
        fields = common | {"schemaVersion","catalog","provenance","provenanceSha256","retainedAssets"}
        require(fields <= manifest.keys() <= fields|{"ancestors"} and type(manifest["schemaVersion"]) is int
                and manifest["schemaVersion"]==1,"Unsupported release descriptor")
        ancestors = manifest.get("ancestors",[])
        require(isinstance(ancestors,list) and all(isinstance(v,str) and HASH.fullmatch(v) and v!=version for v in ancestors)
                and len(set(ancestors))==len(ancestors), "Invalid catalog ancestors")
        proof = manifest["provenanceSha256"]
        require(SHA.fullmatch(proof) and manifest["catalog"]==f"catalogs/{version}/index.json" and
                manifest["provenance"]==f"catalogs/{version}/provenance-{proof[:16]}.json", "Invalid catalog/provenance paths")
        retained = manifest["retainedAssets"]
        require(inspect_names(retained) <= keys, "Retained theory is absent from the active collection")
        require(not (retained.keys() & assets.keys()), "Retained and active file lists overlap")
        names |= {manifest["catalog"],manifest["provenance"]} | retained.keys()
    else:
        require(set(manifest)==common,"Unknown legacy manifest fields")
    sources = {name:file_at(root,name) for name in names}
    sizes = {name:file.stat().st_size for name,file in sources.items()}
    require(sum(sizes.values())<limit, "Complete package including retained files exceeds Pages budget")
    output.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as staging:
        site = Path(staging)/"site"
        for name, source in sources.items():
            target = site/name
            target.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(source,target)
        body_links = {}
        for name, expected in {**assets,**retained}.items():
            target = site/name
            with target.open("rb") as stream:
                actual = hashlib.file_digest(stream,"sha256").hexdigest()
            require(actual[:16]==expected,f"File hash mismatch: {name}")
            media = MEDIA.fullmatch(name)
            if media:
                require(actual.startswith(media[1]),f"Content-addressed media mismatch: {name}")
                with target.open("rb") as stream:
                    head = stream.read(16)
                require(head.startswith((b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff", b"GIF87a", b"GIF89a", b"\x1aE\xdf\xa3"))
                        or head[:4]==b"RIFF" and head[8:12]==b"WEBP" or head[4:8]==b"ftyp",
                        f"File is not a public image/video: {name}")
            else:
                match = BODY.fullmatch(name)
                refs = read_body(target,f"{match[1]}/{match[2]}")
                require(refs.media <= names and refs.theories <= keys,f"Unpackaged body dependency: {name}")
                body_links[name] = refs
        if modern:
            raw = (site/manifest["provenance"]).read_bytes()
            require(sha(raw)==proof,"Provenance checksum mismatch")
            check_catalog(manifest,json_value((site/manifest["catalog"]).read_bytes()),json_value(raw),body_links,sizes)
        site.rename(output)
    return len(names),sum(sizes.values())


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root",type=Path,default=Path(__file__).resolve().parents[1])
    parser.add_argument("--output",type=Path,default=Path("_site"))
    args = parser.parse_args()
    count,size = package(args.root,args.output)
    print(f"Verified {count} public files, {size:,} bytes")
