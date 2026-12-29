"""Creates and updates projects with Copier. Skipped if the command `copier` is not available.

Copier only sees what is committed, so the tests commit copier.yml and template/ to a temporary repository and tag it.
Home directory and Git configuration are temporary as well.
"""

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
TEMPLATE = PROJECT / "template"
STARTER_FILES = ("AGENTS.md", "README.md", "doc/README.md", "doc/writing-docs.md", "doc/plans/README.md", "doc/research/README.md")
SKILL = ".agents/skills/ai-commit/SKILL.md"


@unittest.skipUnless(shutil.which("copier"), "Copier is not installed")
class CopierTest(unittest.TestCase):
    def setUp(self):
        base = Path(tempfile.mkdtemp(prefix="starter-test-"))
        self.addCleanup(shutil.rmtree, base)
        self.upstream, self.project, home = base / "upstream", base / "project", base / "home"
        home.mkdir()
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        self.env.update(HOME=str(home), XDG_CONFIG_HOME=str(home), GIT_CONFIG_NOSYSTEM="1", GIT_TERMINAL_PROMPT="0")
        (home / ".gitconfig").write_text("[user]\n\tname = Test\n\temail = test@example.invalid\n", encoding="utf-8")

        shutil.copytree(TEMPLATE, self.upstream / "template", symlinks=True, ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copy(PROJECT / "copier.yml", self.upstream)
        self.run_in(self.upstream, "git", "init", "-q")
        self.release("v1.0.0")

    def run_in(self, folder, *cmd):
        r = subprocess.run(cmd, cwd=folder, env=self.env, stdin=subprocess.DEVNULL, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, f"{' '.join(map(str, cmd))} failed:\n{r.stdout}{r.stderr}")
        return r.stdout + r.stderr

    def commit(self, folder):
        self.run_in(folder, "git", "add", "-A")
        self.run_in(folder, "git", "commit", "-qm", "Commit")

    def release(self, tag):
        self.commit(self.upstream)
        self.run_in(self.upstream, "git", "tag", tag)

    def copy(self, *args):
        return self.run_in(self.upstream.parent, "copier", "copy", "--defaults", *args, str(self.upstream), str(self.project))

    def write(self, name, text, folder=None):
        path = (folder or self.project) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def read(self, name):
        return (self.project / name).read_text(encoding="utf-8")

    def content(self, folder):
        """-> {path: content, or target of a link}, with the executable bit"""
        result = {}
        for path in folder.rglob("*"):
            name = path.relative_to(folder).as_posix()
            if path.is_symlink():
                result[name] = os.readlink(path)
            elif path.is_file() and not name.startswith(".git/"):
                result[name] = path.read_bytes(), os.access(path, os.X_OK)
        return result

    def test_new_project_equals_a_manual_copy(self):
        out = self.copy()
        self.assertIn("git config core.hooksPath .githooks", out)
        generated, manual = self.content(self.project), self.content(self.upstream / "template")
        self.assertIn("v1.0.0", generated.pop(".copier-answers.yml")[0].decode())
        del manual["{{_copier_conf.answers_file}}.jinja"]
        self.assertEqual(generated, manual)

    def test_existing_project_keeps_its_files(self):
        own = {name: f"Own {name}\n" for name in (
            *STARTER_FILES, "CLAUDE.md", ".gitattributes", ".githooks/pre-push", ".claude/skills/own/SKILL.md", ".claude/settings.json")}
        for name, text in own.items():
            self.write(name, text)
        self.run_in(self.project, "git", "init", "-q")
        self.write(".git/hooks/pre-commit", "own hook\n")
        self.commit_without_hooks()
        out = self.copy()
        for name, text in own.items():
            self.assertEqual(self.read(name), text, name)
        self.assertEqual(self.read(".git/hooks/pre-commit"), "own hook\n")
        self.assertEqual(self.read(".claude/skills/ai-commit/SKILL.md"), self.read(SKILL))
        for hint in ("@AGENTS.md", "doc/plans/", "doc/research/", "linguist-generated=true", "Husky"):
            self.assertIn(hint, out)

    def commit_without_hooks(self):
        self.run_in(self.project, "git", "add", "-A")
        self.run_in(self.project, "git", "commit", "-qnm", "Commit")

    def test_existing_link_to_the_skills_folder(self):
        """The layout of text-first-demo: .claude/skills is a link to .agents/skills."""
        self.write(".agents/skills/own/SKILL.md", "Own skill\n")
        (self.project / ".claude").mkdir()
        (self.project / ".claude/skills").symlink_to("../.agents/skills")
        self.copy("-d", "claude_links=false")
        self.assertEqual(os.readlink(self.project / ".claude/skills"), "../.agents/skills")
        self.assertEqual(self.read(".claude/skills/ai-commit/SKILL.md"), self.read(SKILL))
        self.assertEqual(self.read(".claude/skills/own/SKILL.md"), "Own skill\n")

    def test_only_the_skills(self):
        self.copy("-d", "starter_files=false")
        for name in STARTER_FILES:
            self.assertFalse((self.project / name).exists(), name)
        self.assertTrue((self.project / SKILL).is_file())

    def test_skill_without_scripts_brings_nothing_else(self):
        self.copy("-d", "starter_files=false", "-d", "skills=[doc-gardening]")
        self.assertEqual(set(self.content(self.project)),
                         {".agents/skills/doc-gardening/SKILL.md", ".claude/skills/doc-gardening", ".copier-answers.yml"})

    def test_only_the_starter_files(self):
        out = self.copy("-d", "skills=[]")
        self.assertEqual(set(self.content(self.project)), {*STARTER_FILES, ".copier-answers.yml"})
        self.assertNotIn("hooksPath", out)

    def installed(self, *args):
        self.copy(*args)
        self.run_in(self.project, "git", "init", "-q")
        self.write("AGENTS.md", "Own rules\n")
        self.commit(self.project)

    def update(self):
        return self.run_in(self.project, "copier", "update", "--defaults")

    def test_update_changes_skills_but_not_project_files(self):
        self.installed()
        (self.project / "doc/README.md").unlink()
        self.write("doc/research/links.md", "Own links\n")
        self.write("doc/plans/2026-01-31-own.md", "Own plan\n")
        self.commit(self.project)
        for name in (*STARTER_FILES, ".gitattributes", SKILL, ".ai-commit/pricing.json"):
            self.write(f"template/{name}", "New upstream version\n", self.upstream)
        self.write("template/.ai-commit/new.py", "New file\n", self.upstream)
        self.release("v1.1.0")
        attributes, readme, research = self.read(".gitattributes"), self.read("README.md"), self.read("doc/research/README.md")
        plans = self.read("doc/plans/README.md")
        self.assertIn("https://github.com/emboss/text-first-starter/releases", self.update().splitlines())
        for name in (SKILL, ".ai-commit/pricing.json"):
            self.assertEqual(self.read(name), "New upstream version\n", name)
        self.assertEqual(self.read(".ai-commit/new.py"), "New file\n")
        self.assertEqual((self.read("AGENTS.md"), self.read("README.md"), self.read(".gitattributes")),
                         ("Own rules\n", readme, attributes))
        self.assertEqual((self.read("doc/research/README.md"), self.read("doc/research/links.md")), (research, "Own links\n"))
        self.assertEqual((self.read("doc/plans/README.md"), self.read("doc/plans/2026-01-31-own.md")), (plans, "Own plan\n"))
        self.assertFalse((self.project / "doc/README.md").exists(), "deleted starter files don't come back")
        self.assertIn("v1.1.0", self.read(".copier-answers.yml"))

    def test_update_adds_a_selected_skill(self):
        self.installed("-d", "skills=[ai-commit]")
        self.assertFalse((self.project / ".claude/skills/doc-gardening").exists())
        self.write("template/.ai-commit/new.py", "New file\n", self.upstream)
        self.release("v1.1.0")
        self.run_in(self.project, "copier", "update", "--defaults", "-d", "skills=[ai-commit, doc-gardening]")
        self.assertIn("name: doc-gardening", self.read(".claude/skills/doc-gardening/SKILL.md"))
        self.assertFalse((self.project / ".agents/skills/document-codebase").exists())
        self.assertEqual(self.read("AGENTS.md"), "Own rules\n")

    def test_update_removes_a_deselected_skill(self):
        self.installed()
        self.run_in(self.project, "copier", "update", "--defaults", "-d", "skills=[]")
        self.assertEqual(set(self.content(self.project)), {*STARTER_FILES, ".copier-answers.yml", ".gitattributes"})

    def test_update_keeps_own_changes_to_a_skill(self):
        self.installed()
        original = self.read(SKILL)
        self.write(SKILL, original + "\nOwn addition.\n")
        self.commit(self.project)
        self.write(f"template/{SKILL}", original.replace("# Prepare an AI-documented commit", "# New heading"), self.upstream)
        self.release("v1.1.0")
        self.update()
        self.assertIn("# New heading\n", self.read(SKILL))
        self.assertIn("\nOwn addition.\n", self.read(SKILL))
        self.assertNotIn("<<<<<<<", self.read(SKILL))


if __name__ == "__main__":
    unittest.main()
