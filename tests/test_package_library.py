import base64
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
from package_library import BOOKS, package, sha


def raw(value):
    return (json.dumps(value,ensure_ascii=False,separators=(",",":"))+"\n").encode()


class MirrorTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root, self.out = Path(temp.name)/"mirror",Path(temp.name)/"site"
        self.root.mkdir()
        self.write("index.html",b"<title>KMLE</title>")
        self.write(".nojekyll",b"")
        self.write("secrets/example.txt",b"private")
        self.write("original.pdf",b"%PDF-1.7")
        self.image = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jE1kAAAAASUVORK5CYII=")
        self.media = "media/"+sha(self.image)[:24]+".png"
        self.write(self.media,self.image)

    def write(self,name,body):
        file = self.root/name
        file.parent.mkdir(parents=True,exist_ok=True)
        file.write_bytes(body)

    def body(self,key,text):
        return ("globalThis.DAPCHIGI_THEORY_CONTENT ??= {}; globalThis.DAPCHIGI_THEORY_CONTENT["
                +json.dumps(key)+"] = "+json.dumps({"key":key,"html":text},ensure_ascii=False)+";\n").encode()

    def fixture(self,modern=False):
        assets = {self.media:sha(self.image)[:16]}
        books,entries,proof,retained = [],{},{},{}
        for i,slug in enumerate(sorted(BOOKS),1):
            key = f"{slug}/{i}"
            html = f'<p>{i}</p><img src="__KMLE_BASE__{self.media}">'
            body = self.body(key,html)
            digest = sha(body)[:16]
            path = f"theories/{key}.js"
            if modern and i==1:
                old = self.body(key,"<p>old</p>")
                self.write(path,old)
                retained[path] = sha(old)[:16]
                path = f"theories/{key}-{digest}.js"
            self.write(path,body)
            assets[path] = digest
            books.append(dict(id=slug,title=slug,chapters=[dict(id="1",title="chapter",theories=[key])]))
            entries[key] = dict(title="Title",book=slug,chapters=["1"],file=path,files=[path,self.media],
                                bytes=len(body)+len(self.image),headings=[])
            proof[key] = dict(sha256=sha(f"source {key}".encode()),internalLinks=[])
        index = dict(version="",base="../dapchigi-kmle/",books=books,entries=entries,assets=assets)
        version = sha(json.dumps(index,ensure_ascii=False,sort_keys=True).encode())[:16]
        index["version"] = version
        manifest = dict(version=version,books=20,theories=len(entries),assets=assets)
        if modern:
            provenance = raw(dict(repository="https://github.com/shinmg33/KMLE-dictionary",authorizedOn="2026-12-03",
                                  scope="KMLE written-exam theory only; no problems, solutions, or CPX/OSCE",sources=proof))
            digest = sha(provenance)
            manifest.update(schemaVersion=1,catalog=f"catalogs/{version}/index.json",
                            provenance=f"catalogs/{version}/provenance-{digest[:16]}.json",
                            provenanceSha256=digest,retainedAssets=retained,ancestors=[])
            self.write(manifest["catalog"],raw(index))
            self.write(manifest["provenance"],provenance)
        self.write("library.json",raw(manifest))
        return manifest

    def test_legacy_descriptor_is_served_unchanged_and_only_lists_public_files(self):
        manifest = self.fixture()
        package(self.root,self.out)
        self.assertEqual((self.out/"library.json").read_bytes(),raw(manifest))
        self.assertEqual({p.relative_to(self.out).as_posix() for p in self.out.rglob("*") if p.is_file()},
                         set(manifest["assets"])|{"index.html","library.json",".nojekyll"})

    def test_updated_catalog_serves_old_and_new_scripts_and_provenance(self):
        manifest = self.fixture(True)
        count,size = package(self.root,self.out)
        names = set(manifest["assets"])|set(manifest["retainedAssets"])|{"index.html","library.json",".nojekyll",
                manifest["catalog"],manifest["provenance"]}
        self.assertEqual(count,len(names))
        self.assertEqual(size,sum((self.root/n).stat().st_size for n in names))
        for n in names:
            self.assertEqual((self.root/n).read_bytes(),(self.out/n).read_bytes(),n)

    def test_wrong_digest_in_retained_file_or_provenance_is_rejected_without_output(self):
        manifest = self.fixture(True)
        retained = next(iter(manifest["retainedAssets"]))
        old = (self.root/retained).read_bytes()
        self.write(retained,b"new material")
        with self.assertRaisesRegex(ValueError,"hash mismatch"):
            package(self.root,self.out)
        self.assertFalse(self.out.exists())
        self.write(retained,old)
        self.write(manifest["provenance"],b"{}")
        with self.assertRaisesRegex(ValueError,"checksum"):
            package(self.root,self.out)

    def test_total_budget_includes_history_and_unrelated_assets_are_rejected(self):
        manifest = self.fixture(True)
        total = sum(f.stat().st_size for f in self.root.rglob("*") if f.is_file())-len(b"private%PDF-1.7")
        with self.assertRaisesRegex(ValueError,"budget"):
            package(self.root,self.out,total)
        for name in ("../private.pdf","media/../../private.pdf","theories/cpx/1.js","theories/book-62/5.js",
                     "catalogs/private.json"):
            with self.subTest(name=name):
                self.write("library.json",raw({**manifest,"retainedAssets":{name:"a"*16}}))
                with self.assertRaises(ValueError):
                    package(self.root,self.out)
                self.assertFalse(self.out.exists())

    def test_bad_catalog_body_or_content_address_is_rejected(self):
        manifest = self.fixture(True)
        index = json.loads((self.root/manifest["catalog"]).read_bytes())
        index["books"][0]["title"]="altered"
        self.write(manifest["catalog"],raw(index))
        with self.assertRaisesRegex(ValueError,"Catalog version"):
            package(self.root,self.out)
        manifest = self.fixture(False)
        body = next(k for k in manifest["assets"] if k.endswith(".js"))
        otherkey = "circulation/99999"
        payload = self.body(otherkey,"<p>other</p>")
        self.write(body,payload)
        manifest["assets"][body]=sha(payload)[:16]
        self.write("library.json",raw(manifest))
        with self.assertRaisesRegex(ValueError,"Invalid theory script"):
            package(self.root,self.out)
        manifest = self.fixture(False)
        # Keep the short checksum correct but alter the full filename's content address.
        media = "media/"+sha(self.image)[:16]+"00000000.png"
        self.write(media,self.image)
        manifest["assets"][media]=manifest["assets"][self.media]
        self.write("library.json",raw(manifest))
        with self.assertRaisesRegex(ValueError,"Content-addressed"):
            package(self.root,self.out)
