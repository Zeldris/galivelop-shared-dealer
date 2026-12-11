"""tools/start.sh with a fake `gh` and a copy of the checkout in a path with a space, an `ñ` and a quote."""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "tools" / "start.sh"
BASH = shutil.which("bash")

# GH_GREEN: "branch=id" words; GH_FAIL: the download leaves a partial file and fails.
FAKE_GH = r'''#!/usr/bin/env bash
cmd="$1 $2"
branch="" dir=""
while [ $# -gt 0 ]; do
    case "$1" in
        --branch) branch="$2"; shift ;;
        -D) dir="$2"; shift ;;
    esac
    shift
done
if [ "$cmd" = "run list" ]; then
    echo "list $branch" >>"$GH_LOG"
    for word in ${GH_GREEN:-}; do
        [ "${word%=*}" != "$branch" ] || echo "${word##*=}"
    done
else
    echo partial >"$dir/gvsd-app"
    if [ -n "${GH_FAIL:-}" ]; then echo "fake gh: download failed" >&2; exit 1; fi
    printf '#!/usr/bin/env bash\nexec "$GVSD_BIN" "$@"\n' >"$dir/gvsd-app"
fi
'''


@unittest.skipIf(sys.platform == "win32" or BASH is None, "tools/start.sh needs bash on a POSIX system")
class StartScript(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.repo = root / "a ñ 'repo"
        self.home = root / "home ñ"
        self.tmpdir = root / "tmp"
        self.log = root / "gh.log"
        fake = root / "bin"
        for folder in (self.repo / "tools", self.repo / "gvsd", self.home, self.tmpdir, fake):
            folder.mkdir(parents=True)
        shutil.copy(SCRIPT, self.repo / "tools" / "start.sh")
        (self.repo / "gvsd" / "__init__.py").write_text("")
        (self.repo / "gvsd" / "__main__.py").write_text("import sys\nprint('fake gvsd', *sys.argv[1:])\n")
        (fake / "gh").write_text(FAKE_GH)
        (fake / "gh").chmod(0o755)
        # No GIT_* (the check also runs inside git hooks) and no installed gvsd, so the wrapper is written.
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_") and k != "GVSD_BIN"}
        path = [d for d in self.env["PATH"].split(os.pathsep) if d and not os.path.exists(os.path.join(d, "gvsd"))]
        # LC_ALL=C: bash then quotes the `ñ` as $'...', which /bin/sh may not expand.
        self.env.update(PATH=os.pathsep.join([str(fake), *path]), HOME=str(self.home), TMPDIR=str(self.tmpdir),
                        GH_LOG=str(self.log), LC_ALL="C", GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
        self.git("init", "-q")
        self.git("checkout", "-q", "-b", "work")
        self.git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "x")

    def git(self, *args):
        subprocess.run(["git", "-C", str(self.repo), *args], env=self.env, check=True)

    def start(self, *args, green="work=1", **env):
        return subprocess.run([BASH, str(self.repo / "tools" / "start.sh"), *args], capture_output=True,
                              encoding="utf-8", errors="replace", env={**self.env, "GH_GREEN": green, **env},
                              cwd=self.home, timeout=60)

    def asked(self):
        return [line.split()[1] for line in self.log.read_text().splitlines()]

    def test_wrapper_runs_this_checkout_from_a_path_with_space_n_tilde_and_quote(self):
        done = self.start("hello", "two words")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("fake gvsd hello two words", done.stdout)
        wrapper = (self.home / ".cache" / "gvsd" / "gvsd").read_text(encoding="utf-8", errors="replace")
        self.assertEqual(wrapper.splitlines()[0], "#!/usr/bin/env bash")
        self.assertEqual(list(self.tmpdir.iterdir()), [])

    def test_no_green_run_says_which_branches_it_tried(self):
        done = self.start(green="")
        self.assertEqual(done.returncode, 1)
        self.assertIn("no green run of app-binary.yml on work nor main;", done.stderr)
        self.assertEqual(self.asked(), ["work", "main"])

    def test_branch_without_runs_downloads_from_main(self):
        done = self.start(green="main=7")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("from run 7 (main)", done.stdout)

    def test_branch_with_a_run_does_not_ask_for_main(self):
        done = self.start(green="work=3 main=7")
        self.assertIn("from run 3 (work)", done.stdout, done.stderr)
        self.assertEqual(self.asked(), ["work"])

    def test_detached_head_asks_only_for_main(self):
        self.git("checkout", "-q", "--detach")
        done = self.start(green="main=7")
        self.assertIn("from run 7 (main)", done.stdout, done.stderr)
        self.assertEqual(self.asked(), ["main"])

    def test_main_without_runs_is_asked_once(self):
        self.git("checkout", "-q", "-b", "main")
        done = self.start(green="")
        self.assertIn("no green run of app-binary.yml on main;", done.stderr)
        self.assertEqual(self.asked(), ["main"])

    def test_failed_download_leaves_no_temp_folder(self):
        done = self.start(GH_FAIL="1")
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("fake gh: download failed", done.stderr)
        self.assertEqual(list(self.tmpdir.iterdir()), [])
        self.assertFalse((self.home / ".local" / "bin" / "gvsd-app").exists())


if __name__ == "__main__":
    unittest.main()
