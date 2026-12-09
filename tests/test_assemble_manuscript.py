import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = REPO_ROOT / ".agents" / "skills" / "story-development" / "scripts"
ASSEMBLER = SCRIPTS / "assemble_manuscript.py"
sys.path.insert(0, str(SCRIPTS))

from validate_story import assemble_manuscript, chapter_files  # noqa: E402


def run(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(ASSEMBLER), *args],
        cwd=REPO_ROOT,
        text=True,
        capture_output=True,
        check=False,
    )


class AssembleManuscriptTests(unittest.TestCase):
    def make_story(self, root: Path) -> Path:
        story = root / "story"
        chapters = story / "working" / "chapters"
        chapters.mkdir(parents=True)
        (chapters / "02-second.md").write_text("## Two\n\nLater.\n\n\n", encoding="utf-8")
        (chapters / "01-first.md").write_text("# Title\n\n## One\n\nFirst.", encoding="utf-8")
        return story

    def test_writes_the_aggregate_the_validator_expects(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            story = self.make_story(Path(temporary))
            result = run(str(story))
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("wrote: working/manuscript.md (2 chapters", result.stdout)
            manuscript = story / "working" / "manuscript.md"
            self.assertEqual(
                manuscript.read_text(encoding="utf-8"),
                "# Title\n\n## One\n\nFirst.\n\n---\n\n## Two\n\nLater.\n",
            )
            self.assertEqual(
                manuscript.read_text(encoding="utf-8"),
                assemble_manuscript(chapter_files(story)),
            )
            self.assertEqual(
                sorted(path.name for path in (story / "working").iterdir()),
                ["chapters", "manuscript.md"],
            )

    def test_second_run_reports_unchanged(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            story = self.make_story(Path(temporary))
            run(str(story))
            result = run(str(story))
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("unchanged:", result.stdout)

    def test_check_reports_missing_and_stale_without_writing(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            story = self.make_story(Path(temporary))
            manuscript = story / "working" / "manuscript.md"
            missing = run(str(story), "--check")
            self.assertEqual(missing.returncode, 1)
            self.assertFalse(manuscript.exists())

            run(str(story))
            self.assertEqual(run(str(story), "--check").returncode, 0)

            chapter = story / "working" / "chapters" / "02-second.md"
            chapter.write_text("## Two\n\nRevised.\n", encoding="utf-8")
            before = manuscript.read_text(encoding="utf-8")
            stale = run(str(story), "--check")
            self.assertEqual(stale.returncode, 1)
            self.assertIn("stale:", stale.stdout)
            self.assertEqual(manuscript.read_text(encoding="utf-8"), before)

    def test_story_without_chapters_is_an_error_and_keeps_its_manuscript(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            story = Path(temporary) / "story"
            (story / "working").mkdir(parents=True)
            manuscript = story / "working" / "manuscript.md"
            manuscript.write_text("Whole story.\n", encoding="utf-8")
            result = run(str(story))
            self.assertEqual(result.returncode, 2)
            self.assertIn("nothing to assemble", result.stderr)
            self.assertEqual(manuscript.read_text(encoding="utf-8"), "Whole story.\n")

    def test_refuses_a_symlinked_manuscript(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            story = self.make_story(Path(temporary))
            target = Path(temporary) / "elsewhere.md"
            target.write_text("Keep.\n", encoding="utf-8")
            (story / "working" / "manuscript.md").symlink_to(target)
            result = run(str(story))
            self.assertEqual(result.returncode, 2)
            self.assertEqual(target.read_text(encoding="utf-8"), "Keep.\n")


if __name__ == "__main__":
    unittest.main()
