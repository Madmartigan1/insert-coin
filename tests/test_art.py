"""sync_thumbnails.py, the box-art check and download, with the network faked: the art server not answering,
GitHub's lists (and its occasional errors), and what is saved for next time."""
import io, json, os, runpy, shutil, unittest, urllib.error
from contextlib import redirect_stdout
from unittest import mock
import support as S
import paths

SCRIPT = os.path.join(S.ROOT, "sync_thumbnails.py")
NES = "Nintendo - Nintendo Entertainment System"
SNES = "Nintendo - Super Nintendo Entertainment System"


class Net:
    """A fake internet: the art server sends 404s; GitHub sends each repository's list (whole, or one picture folder
    at a time), or errors."""
    def __init__(self, errors=None, folder_errors=()):
        self.errors = dict(errors or {})                  # repository -> how many 500s for its whole list (99: never)
        self.folder_errors = set(folder_errors)           # repositories whose folder lists fail too
        self.calls = []

    def __call__(self, req, timeout=None):
        url = req.full_url if hasattr(req, "full_url") else req
        self.calls.append(url)
        if "thumbnails.libretro.com" in url: raise urllib.error.HTTPError(url, 404, "Not Found", {}, None)
        if "api.github.com" in url:
            repo = urllib.parse.unquote(url.split("/repos/libretro-thumbnails/")[1].split("/")[0])
            names = {"Nintendo_-_Nintendo_Entertainment_System": ["Star Pilot (USA)", "Comet Dash (USA)"],
                     "Nintendo_-_Super_Nintendo_Entertainment_System": ["Pixel Knights, The (Europe)"],
                     "MAME": ["Moon Raiders"]}.get(repo, [])
            kinds = ("Named_Boxarts", "Named_Snaps", "Named_Titles")
            sha = url.split("/git/trees/")[1].split("?")[0]
            if "recursive=1" in url:                                         # the whole list
                if self.errors.get(repo, 0) > 0:
                    self.errors[repo] -= 1; raise urllib.error.HTTPError(url, 500, "Internal Server Error", {}, None)
                tree = [{"path": f"{t}/{n}.png", "type": "blob", "size": 1000} for n in names for t in kinds]
            elif repo in self.folder_errors: raise urllib.error.HTTPError(url, 500, "Internal Server Error", {}, None)
            elif sha == "master":                                            # the top folder: one entry per folder
                tree = [{"path": t, "type": "tree", "sha": f"sha-{t}"} for t in kinds] + [{"path": "README.md", "type": "blob"}]
            else:                                                            # one picture folder
                tree = [{"path": f"{n}.png", "type": "blob", "size": 1000} for n in names]
            return io.BytesIO(json.dumps({"tree": tree}).encode())
        raise urllib.error.URLError("no network in tests")


import urllib.parse  # noqa: E402  (used by Net)


def run(net, *args):
    out = io.StringIO()
    with mock.patch("urllib.request.urlopen", net), mock.patch("time.sleep", lambda s: None), \
         mock.patch("sys.argv", ["sync_thumbnails.py", "--dry", *args]), redirect_stdout(out):
        try: runpy.run_path(SCRIPT, run_name="__main__")
        except SystemExit: pass
    return out.getvalue()


def line(out, system):
    return next((ln for ln in out.splitlines() if ln.startswith(system + " ")), "")


class BoxArtCheck(unittest.TestCase):
    def setUp(self):
        S.reset()
        S.write(f"{paths.RA}/playlists/{NES}.lpl", {"version": "1.5", "items": [
            {"path": "/x/a.nes", "label": "Star Pilot (USA)", "core_path": "DETECT", "db_name": f"{NES}.lpl"},
            {"path": "/x/b.nes", "label": "Comet Dash (USA)", "core_path": "DETECT", "db_name": f"{NES}.lpl"}]})
        S.write(f"{paths.RA}/playlists/{SNES}.lpl", {"version": "1.5", "items": [
            {"path": "/x/c.sfc", "label": "Pixel Knights, The (Europe)", "core_path": "DETECT", "db_name": f"{SNES}.lpl"}]})
        shutil.rmtree(paths.THUMB_SYNC_CACHE, ignore_errors=True)

    def test_github_when_the_server_doesnt_answer(self):
        net = Net()
        out = run(net)
        self.assertIn("TOTAL downloads: 9", out)                            # 3 games x 3 kinds of picture
        self.assertIn("Looking up box art: 2 of 2 systems", out)
        self.assertIn("came from the libretro-thumbnails repositories on GitHub", out)
        server = [u for u in net.calls if "thumbnails.libretro.com" in u]
        self.assertLessEqual(len(server), 3 + 2)                            # gives up on it (threads may overlap)
        again = Net(); out2 = run(again)
        self.assertEqual(again.calls, [])                                   # the next check needs no network
        self.assertIn("TOTAL downloads: 9", out2)

    def test_a_github_error_is_tried_again(self):
        out = run(Net({"Nintendo_-_Super_Nintendo_Entertainment_System": 2}))   # two 500s, then the list
        self.assertIn("exact     3", line(out, SNES))

    def test_a_list_github_couldnt_send_isnt_saved_as_empty(self):
        snes = "Nintendo_-_Super_Nintendo_Entertainment_System"
        out = run(Net({snes: 99}, folder_errors=[snes]))
        self.assertIn("couldn't get the box-art list", out)
        self.assertIn("not-on-server     3", line(out, SNES))
        self.assertIn("TOTAL downloads: 6", out)
        self.assertEqual(json.load(open(f"{paths.THUMB_SYNC_CACHE}/lists-missing.json")), [SNES])   # told to the app
        out2 = run(Net())                                                   # GitHub answers next time
        self.assertIn("TOTAL downloads: 9", out2)
        self.assertEqual(json.load(open(f"{paths.THUMB_SYNC_CACHE}/lists-missing.json")), [])

    def test_a_big_list_github_wont_send_whole_comes_folder_by_folder(self):
        snes = "Nintendo_-_Super_Nintendo_Entertainment_System"
        net = Net({snes: 99})                                               # the whole list never comes (FBNeo did that)
        out = run(net)
        self.assertIn("exact     3", line(out, SNES))
        self.assertNotIn("couldn't get", out)
        self.assertEqual(len([u for u in net.calls if snes in u and "recursive" in u]), 3)   # tried 3 times first
        self.assertEqual(len([u for u in net.calls if snes in u and "recursive" not in u]), 4)  # top + 3 folders

    def test_an_empty_list_from_an_older_version_is_asked_again(self):
        idx = f"{paths.THUMB_SYNC_CACHE}/idx"; os.makedirs(idx, exist_ok=True)
        for t in ("Named_Boxarts", "Named_Snaps", "Named_Titles"):           # what 1.0.0-rc.1 saved after an error
            json.dump({"source": "github", "files": {}}, open(f"{idx}/{SNES}__{t}.json", "w"))
        out = run(Net())
        self.assertIn("exact     3", line(out, SNES))

    def test_the_same_picture_is_downloaded_once(self):
        for name in ("MAME 2003-Plus", "MAME 2003"):                         # both use the shared MAME pictures
            S.write(f"{paths.RA}/playlists/{name}.lpl", {"version": "1.5", "items": [
                {"path": "/x/moon.zip", "label": "Moon Raiders", "core_path": "DETECT", "db_name": f"{name}.lpl"}]})
        out = run(Net())
        self.assertIn("TOTAL downloads: 12", out)                           # 9 + Moon Raiders' 3 once, not twice


if __name__ == "__main__":
    unittest.main()
