"""The structure of this repository and of template/: links, documentation, one entry per skill."""

import os
import re
import unittest
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
TEMPLATE = PROJECT / "template"
SKILLS = sorted(folder.name for folder in (TEMPLATE / ".agents/skills").iterdir() if folder.is_dir())
# Skills only for this repository are folders in .agents/skills/, the others are links into template/.
OWN_SKILLS = sorted(folder.name for folder in (PROJECT / ".agents/skills").iterdir() if folder.is_dir() and not folder.is_symlink())
IGNORED_FOLDERS = ("ai-log", "plans", "research")  # in doc/


def files(root):
    """All files and links below root, without following links to folders."""
    for folder, folders, names in os.walk(root):
        links = [name for name in folders if (Path(folder) / name).is_symlink()]
        folders[:] = [name for name in folders if name not in (".git", "__pycache__") and name not in links]
        yield from (Path(folder) / name for name in names + links)


def read(path):
    return path.read_text(encoding="utf-8")


def front_matter(skill_file):
    return re.match(r"---\n(.*?)\n---\n", read(skill_file), re.S).group(1)


class SkillTest(unittest.TestCase):
    """Applies to every skill in template/.agents/skills/."""

    def each_skill(self):
        self.assertTrue(SKILLS)
        for skill in SKILLS:
            with self.subTest(skill=skill):
                yield skill

    def test_front_matter(self):
        for skill in self.each_skill():
            header = front_matter(TEMPLATE / f".agents/skills/{skill}/SKILL.md")
            self.assertIn(f"name: {skill}", header.splitlines())
            self.assertRegex(header, r"(?m)^description: \S.{20,}")

    def test_links(self):
        """Claude Code reads .claude/skills/, everyone else .agents/skills/. This repository uses its own skills."""
        for skill in self.each_skill():
            for root in (TEMPLATE, PROJECT):
                link = root / ".claude/skills" / skill
                self.assertEqual(os.readlink(link), f"../../.agents/skills/{skill}")
                self.assertTrue((link / "SKILL.md").is_file())
            self.assertEqual(os.readlink(PROJECT / ".agents/skills" / skill), f"../../template/.agents/skills/{skill}")

    def test_documentation(self):
        for skill in self.each_skill():
            page = f"doc/skills/{skill}/README.md"
            self.assertTrue((PROJECT / page).is_file())
            self.assertIn(f"]({page})", read(PROJECT / "README.md"))

    def test_can_be_selected_in_copier(self):
        config = read(PROJECT / "copier.yml")
        default = re.search(r'default: "\[(.*)\]"', config).group(1)
        self.assertEqual(sorted(default.split(", ")), SKILLS)
        for skill in self.each_skill():
            self.assertRegex(config, rf'(?m)^    "{skill}: .+": {skill}$')
            for folder in (".agents", ".claude"):
                self.assertIn(f"{{% if '{skill}' not in skills %}}/{folder}/skills/{skill}{{% endif %}}", config)


class OwnSkillTest(unittest.TestCase):
    """Skills for working on this repository. Projects don't get them."""

    def test_front_matter_and_link(self):
        self.assertTrue(OWN_SKILLS)
        for skill in OWN_SKILLS:
            with self.subTest(skill=skill):
                header = front_matter(PROJECT / f".agents/skills/{skill}/SKILL.md")
                self.assertIn(f"name: {skill}", header.splitlines())
                self.assertRegex(header, r"(?m)^description: \S.{20,}")
                self.assertEqual(os.readlink(PROJECT / ".claude/skills" / skill), f"../../.agents/skills/{skill}")

    def test_not_part_of_the_starter(self):
        for skill in OWN_SKILLS:
            with self.subTest(skill=skill):
                self.assertNotIn(skill, read(PROJECT / "copier.yml"))
                for path in files(TEMPLATE):
                    self.assertNotIn(skill, path.parts)
                    if not path.is_symlink():
                        self.assertNotIn(skill, read(path), path)

    def test_mentioned_in_the_instructions(self):
        for skill in OWN_SKILLS:
            self.assertIn(f"`{skill}`", read(PROJECT / "AGENTS.md"))


class TemplateTest(unittest.TestCase):
    def test_works_without_copier(self):
        """Only Copier's own file contains template syntax, so everything else can be copied by hand."""
        special = [p.name for p in files(TEMPLATE) if p.name.endswith(".jinja") or "{{" in p.name or "{%" in p.name]
        self.assertEqual(special, ["{{_copier_conf.answers_file}}.jinja"])

    def test_setup_runs_no_code(self):
        self.assertNotRegex(read(PROJECT / "copier.yml"), r"(?m)^_(tasks|migrations|jinja_extensions)\b")

    def test_nothing_specific_to_this_repository(self):
        """Logs, plans, research and skill documentation stay here."""
        self.assertEqual({p.name for p in (TEMPLATE / "doc").iterdir()}, {"README.md", "writing-docs.md", *IGNORED_FOLDERS})
        for folder in IGNORED_FOLDERS:
            self.assertEqual([p.name for p in (TEMPLATE / "doc" / folder).iterdir()], ["README.md"])

    def test_hooks_are_executable(self):
        for hook in (TEMPLATE / ".githooks").iterdir():
            self.assertTrue(os.access(hook, os.X_OK), hook.name)


class IgnoredFoldersTest(unittest.TestCase):
    """Agents ignore collected material, past plans and past conversations unless the user adds a file to the context."""

    def test_rule_and_skills_name_all_folders(self):
        skills = TEMPLATE / ".agents/skills"
        for page in (TEMPLATE / "AGENTS.md", PROJECT / "AGENTS.md", TEMPLATE / "doc/writing-docs.md",
                     skills / "doc-gardening/SKILL.md", skills / "document-codebase/SKILL.md"):
            for folder in IGNORED_FOLDERS:
                with self.subTest(page=str(page.relative_to(PROJECT)), folder=folder):
                    self.assertIn(f"`doc/{folder}/`", read(page))

    def test_approved_plans_are_saved(self):
        """The same rule applies in projects and in this repository."""
        rules = []
        for root in (TEMPLATE, PROJECT):
            with self.subTest(root=root.name):
                rule = re.search(r"(?m)^- When the user approves a plan.*\n(?:  .*\n)*", read(root / "AGENTS.md"))
                self.assertIsNotNone(rule)
                self.assertIn("`doc/plans/YYYY-MM-DD-short-description.md`", rule.group())
                for term in ("YAML front matter", "`clients`", "`models`", "exact model IDs", "session metadata"):
                    self.assertIn(term, rule.group())
                rules.append(rule.group())
        self.assertEqual(len(set(rules)), 1)

    def test_plan_front_matter_example(self):
        guide = read(TEMPLATE / "doc/plans/README.md")
        self.assertRegex(guide, r"(?m)^---\nclients: \[.+\]\nmodels: \[.+\]\n---$")

    def test_names_of_saved_plans(self):
        for plan in (PROJECT / "doc/plans").iterdir():
            if plan.name != "README.md":
                self.assertRegex(plan.name, r"^\d{4}-\d\d-\d\d-[a-z0-9]+(-[a-z0-9]+)*\.md$")

    def test_this_repository_uses_the_same_readme(self):
        for folder in IGNORED_FOLDERS:
            self.assertEqual(os.readlink(PROJECT / f"doc/{folder}/README.md"), f"../../template/doc/{folder}/README.md")


class RepositoryTest(unittest.TestCase):
    def test_no_broken_links(self):
        self.assertEqual([str(p) for p in files(PROJECT) if p.is_symlink() and not p.exists()], [])

    def test_git_attributes_are_the_same(self):
        """Git doesn't follow a link here, so the file exists twice."""
        self.assertEqual(read(PROJECT / ".gitattributes"), read(TEMPLATE / ".gitattributes"))

    def test_relative_links_in_the_documentation(self):
        for page in files(PROJECT):
            if page.suffix != ".md" or page.is_symlink() or re.match(r"\d", page.name):
                continue
            if PROJECT / "doc/research" in page.parents:  # collected material, may contain anything
                continue
            text = re.sub(r"```.*?```", "", read(page), flags=re.S)
            for target in re.findall(r"\]\((?!https?:|mailto:)([^)\s]+)\)", text):
                file, _, anchor = target.partition("#")
                path = page.parent / file if file else page
                with self.subTest(page=str(page.relative_to(PROJECT)), target=target):
                    self.assertTrue(path.exists())
                    if anchor:
                        headings = re.findall(r"(?m)^#+ (.+)$", read(path))
                        self.assertIn(anchor, [re.sub(r"[^\w\- ]", "", h.lower()).replace(" ", "-") for h in headings])

    def test_every_test_folder_is_found(self):
        """unittest silently skips folders without an __init__.py."""
        for test in (PROJECT / "tests").rglob("test_*.py"):
            for folder in test.relative_to(PROJECT).parents:
                if folder.parts:
                    self.assertTrue((PROJECT / folder / "__init__.py").is_file(), folder)


if __name__ == "__main__":
    unittest.main()
