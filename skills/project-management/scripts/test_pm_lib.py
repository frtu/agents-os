"""Tests for pm_lib and scaffold_pm (stdlib unittest, synthetic fixtures).

Run: ./project-management.sh --test
"""
from __future__ import annotations

import json
import re
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path

import pm_lib as lib
import scaffold_pm as orch


class TempVaultTestCase(unittest.TestCase):
    """Base: a temp vault with a notes dir."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.vault = Path(self._tmp.name)
        self.notes = self.vault / "projects"
        self.notes.mkdir(parents=True)

    def tearDown(self):
        self._tmp.cleanup()


class TestProjectPage(unittest.TestCase):
    def test_page_has_full_schema_frontmatter(self):
        text = lib.page("Plan a Garden")
        for key in lib.SCHEMA:
            self.assertIn(f"{key}:", text)
        self.assertIn("# Plan a Garden", text)

    def test_template_and_schema_list_the_same_properties(self):
        block = lib.load_template("project-page.md").split("```yaml\n---\n")[1].split("\n---")[0]
        keys = [line.split(":")[0] for line in block.splitlines()]
        self.assertEqual(keys, list(lib.SCHEMA))

    def test_page_dates_are_filled(self):
        text = lib.page("Plan a Garden")
        self.assertRegex(text, r"(?m)^Created: \d{4}-\d{2}-\d{2}$")
        self.assertRegex(text, r"(?m)^Last Updated: \d{4}-\d{2}-\d{2}$")

    def test_page_embed_points_at_base_view(self):
        text = lib.page("Plan a Garden", base_name="pm")
        self.assertIn("![[pm embed.base#Embedded Epics]]", text)

    def test_safe_name_strips_forbidden_chars(self):
        self.assertEqual(lib._safe_name('a/b:c*"d"?<e>|f#g'), "abcdefg")
        self.assertEqual(lib._safe_name("  spaced   out  "), "spaced out")


class TestKinds(TempVaultTestCase):
    def note(self, name, kind, parent="", project=""):
        stem = lib.prefixed_stem(kind, name)
        folder = lib.placement(self.notes, kind, stem)
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f"{stem}.md").write_text(lib.page(stem, kind, parent, project),
                                           encoding="utf-8")
        return stem

    def test_every_kind_renders_a_valid_page(self):
        for kind in lib.PAGE_TEMPLATES:
            text = lib.page(lib.prefixed_stem(kind, "Item"), kind,
                            lib.prefixed_stem("project", "Up"), lib.prefixed_stem("project", "Top"))
            self.assertEqual(lib.validate_page(text), [], kind)
            self.assertEqual(lib.property_of(text, "Kind"), lib.LABELS["Kind"][kind])
            self.assertEqual(lib.kind_of(text), kind)
            for leftover in ("{Page Name}", "{base-name}", "bug-only", "```"):
                self.assertNotIn(leftover, text, kind)

    def test_prefixed_stem_and_candidates(self):
        self.assertEqual(lib.prefixed_stem("epic", "Raised Beds"), "epic-raised-beds")
        self.assertEqual(lib.prefixed_stem("project", "Plan a Garden"), "initiative-plan-a-garden")
        self.assertEqual(lib.prefixed_stem("bug", "Bed Leaks"), "bug-bed-leaks")
        # a name that already carries the prefix is kept (not doubled): the
        # plain form is still accepted for old pages
        self.assertEqual(lib.stem_candidates("epic", "epic-raised-beds"),
                         ["epic-epic-raised-beds", "epic-raised-beds"])

    def test_stems_are_kebab_case(self):
        for name, stem in (("(Example) Q1: Été & Co.", "epic-example-q1-ete-co"),
                           ("A/B  test_one", "epic-a-b-test-one"),
                           ("word " * 40, "epic-" + "-".join(["word"] * 16)),
                           ("x" * 200, "epic-" + "x" * 80)):
            self.assertEqual(lib.prefixed_stem("epic", name), stem)
        # pages named before 0.10.0 are still found by the same name
        self.note("Old", "epic")
        (self.notes / "epic-(old)-way.md").write_text("---\nKind: epic\n---\n", encoding="utf-8")
        for name in ("(Old) Way", "epic-(old)-way"):
            self.assertEqual(lib.find_page(self.vault, name)[0].stem, "epic-(old)-way", name)
            self.assertEqual(lib.resolve_parent(self.vault, "story", name)[1], "epic-(old)-way")

    def test_links_show_the_title(self):
        self.assertEqual(lib.link("epic-a", 'The [new] "A" | B'), '"[[epic-a|The (new) \\"A\\" - B]]"')
        self.assertEqual((lib.link("epic-a"), lib.link("", "A")), ('"[[epic-a]]"', ""))
        text = '---\nKind: story\nParent: "[[x/epic-a]]"\nProject: plain\n---\n'
        new = lib.relabel(text, {"epic-a": "A (1)", "plain": "P"})
        self.assertIn('Parent: "[[x/epic-a|A (1)]]"\nProject: plain\n', new)
        self.assertEqual(lib.relabel(new, {"epic-a": "A (1)"}), new)
        self.assertEqual(lib.property_of(new, "Parent"), "x/epic-a")

    def test_new_pages_link_to_no_missing_page(self):
        for kind in lib.PAGE_TEMPLATES:
            self.assertNotIn("[[{", lib.page("x", kind), kind)

    def test_placement_containers_leaves_and_product(self):
        ini = lib.prefixed_stem("project", "Plan a Garden")
        epic = lib.prefixed_stem("epic", "Raised Beds")
        self.assertEqual(lib.placement(self.notes, "project", ini),
                         self.notes / "initiative-plan-a-garden")
        self.assertEqual(lib.placement(self.notes, "epic", epic),
                         self.notes / "epic-raised-beds")
        story = lib.prefixed_stem("story", "Side Quest")
        parent = self.notes / "initiative-plan-a-garden" / "initiative-plan-a-garden.md"
        self.assertEqual(lib.placement(self.notes, "story", story, parent),
                         self.notes / "initiative-plan-a-garden")
        self.assertEqual(lib.placement(self.notes, "story", story, product="Seeds"),
                         self.notes)  # product applies to projects only

    def test_defect_section_is_for_bugs_only(self):
        self.assertIn("## Defect", lib.page("bug-bed-leaks", "bug"))
        self.assertNotIn("## Defect", lib.page("story-dig", "story"))

    def test_project_links_to_itself(self):
        text = lib.page("initiative-plan-a-garden")
        self.assertEqual(lib.property_of(text, "Project"), "initiative-plan-a-garden")

    def test_parent_resolves_the_project_at_every_level(self):
        ini = self.note("Plan a Garden", "project")
        epic = self.note("Raised Beds", "epic", ini, ini)
        story = self.note("Build the First Bed", "story", epic, ini)
        for kind, parent in (("epic", ini), ("story", epic), ("story", ini),
                             ("bug", epic), ("task", story)):
            project, stem, path, problem = lib.resolve_parent(self.vault, kind, parent)
            self.assertEqual((project, problem), (ini, ""), (kind, parent))
            self.assertTrue(path and path.is_file(), (kind, parent))

    def test_parent_resolves_by_plain_and_prefixed_name(self):
        ini = self.note("Plan a Garden", "project")
        for given in ("Plan a Garden", ini):
            project, stem, path, problem = lib.resolve_parent(self.vault, "epic", given)
            self.assertEqual((project, stem, problem), (ini, ini, ""))

    def test_wrong_or_missing_parent_is_refused(self):
        ini = self.note("Plan a Garden", "project")
        self.assertIn("story or bug", lib.resolve_parent(self.vault, "task", ini)[3])
        self.assertIn("not found", lib.resolve_parent(self.vault, "epic", "Nowhere")[3])


class TestBaseYaml(unittest.TestCase):
    def test_base_has_kind_filter_and_embed_view(self):
        text = lib.base_yaml()
        self.assertIn("Kind.contains", text)
        self.assertEqual(lib.validate_base(text), [])

    def test_validation_flags_folder_scoping(self):
        bad = lib.base_yaml().replace("Kind.contains", "x.contains")
        bad = bad + "\nfolders: [a]\nthis.file"
        problems = lib.validate_base(bad)
        self.assertTrue(any("no kind filter" in p for p in problems))
        self.assertTrue(any("folder scoping" in p for p in problems))
        self.assertTrue(any("page-dependent" in p for p in problems))


class TestEmbedBase(unittest.TestCase):
    def test_embed_base_is_valid_and_flags_a_fixed_view(self):
        text = lib.base_yaml("embed-base.md")
        self.assertEqual(lib.validate_embed_base(text), [])
        fixed = text + "\n  - type: table\n    name: Fixed\n"
        self.assertIn("Fixed", lib.validate_embed_base(fixed)[0])

    def test_every_embed_in_a_template_points_at_an_existing_view(self):
        views = lib.view_names(lib.base_yaml("embed-base.md"))
        used = set()
        for name in {*lib.PAGE_TEMPLATES.values(), *(t for t, _ in lib.TRACKERS.values())}:
            used |= set(re.findall(r"!\[\[\{base-name\} embed\.base#(.+?)\]\]", lib.load_template(name)))
        self.assertEqual(sorted(used), sorted(views))


class TestTracker(unittest.TestCase):
    PAGE = ("# Workspace Garden\n\nIntro.\n\n## Product area\n\n| a |\n\n"
            "## Dependencies\n\n- none\n")

    def test_portfolio_goes_after_the_product_area_and_changes_nothing_else(self):
        new = lib.add_tracker(self.PAGE, "portfolio", "pm")
        self.assertLess(new.index("## Product area"), new.index("## Portfolio tracker"))
        self.assertLess(new.index(lib.TRACKER_END), new.index("## Dependencies"))
        head, rest = new.split("## Portfolio tracker")
        self.assertEqual(head + rest.split(lib.TRACKER_END + "\n\n")[1], self.PAGE)

    def test_rerun_changes_nothing_and_a_new_base_name_refreshes(self):
        once = lib.add_tracker(self.PAGE, "portfolio", "pm")
        self.assertEqual(lib.add_tracker(once, "portfolio", "pm"), once)
        renamed = lib.add_tracker(once, "portfolio", "plan")
        self.assertIn("![[plan embed.base#Embedded Projects]]", renamed)
        self.assertNotIn("![[pm embed", renamed)

    def test_hand_written_section_or_broken_marker_is_left_alone(self):
        self.assertIsNone(lib.add_tracker("# G\n\n## Portfolio tracker\n\nmine\n", "portfolio"))
        self.assertIsNone(lib.add_tracker(f"# G\n{lib.TRACKER_START}\n", "portfolio"))

    def test_product_skips_headings_inside_code(self):
        page = "# P\n\n```\n## not a heading\n```\n\n## Notes\n"
        new = lib.add_tracker(page, "product")
        self.assertGreater(new.index("## Product tracker"), new.index("## not a heading"))
        self.assertLess(new.index("## Product tracker"), new.index("## Notes"))

    def test_page_without_headings_gets_it_at_the_end(self):
        self.assertTrue(lib.add_tracker("# P\n", "product").startswith("# P\n\n## Product tracker"))


class TestScanAndValidate(TempVaultTestCase):
    def test_scan_finds_kind_notes_only(self):
        (self.notes / "Kinded Note.md").write_text("---\nkind: project\n---\nbody", encoding="utf-8")
        (self.notes / "Plain Note.md").write_text("---\ntags: []\n---\nbody", encoding="utf-8")
        (self.notes / "No Frontmatter.md").write_text("just text", encoding="utf-8")
        found = lib.scan_vault(self.notes)
        self.assertEqual([p.name for p in found], ["Kinded Note.md"])

    def test_validate_page_missing_frontmatter(self):
        self.assertEqual(lib.validate_page("no frontmatter"), ["no frontmatter: the note will never appear in the dashboard"])
        ok = lib.page("Anything")
        self.assertEqual(lib.validate_page(ok), [])


class TestSetProperties(TempVaultTestCase):
    def test_only_the_named_lines_change(self):
        text = lib.page("Plan a Garden")
        new = lib.set_properties(text, {"Status": "blocked"})
        self.assertEqual(new.replace("Status: blocked", "Status: 1-Not Started"), text)

    def test_multi_line_value_is_replaced_whole_and_absent_added(self):
        text = "---\nKind: epic\ndescription: >\n  one\n\n  two\nTags:\n- a\n- b\nOwner:\n---\nDescription: body\n"
        new = lib.set_properties(text, {"Description": '"x"', "Tags": "[]", "Deleted": "true"})
        self.assertEqual(new, "---\nKind: epic\nDescription: \"x\"\nTags: []\nOwner:\nDeleted: true\n---\nDescription: body\n")

    def test_line_endings_are_kept(self):
        text = "---\r\nKind: epic\r\nOwner: a\r\n---\r\nbody\r\nmixed\n"
        self.assertEqual(lib.set_properties(text, {"Owner": '"b"'}),
                         text.replace("Owner: a", 'Owner: "b"'))

    def test_any_text_reads_back_as_given(self):
        for value in ('say "hi": #1 \\ [x]', "it's\ntwo lines", "https://example.com/a?b=c", "- é", "---"):
            rendered, problem = lib.property_line("Description", value)
            text = lib.set_properties(lib.page("P"), {"Description": rendered})
            self.assertEqual((problem, lib.property_of(text, "Description")), ("", value))

    def test_bad_values_are_refused(self):
        for key, value in (("Priority", "urgent"), ("Due-date", "2027-02-30"), ("Due-date", "20270203"),
                           ("Status", "a: b"), ("Kind", "epic"), ("Deleted", "true"), ("Tags", "a")):
            self.assertTrue(lib.property_line(key, value)[1], (key, value))
        self.assertEqual(lib.property_line("Due-date", ""), ("", ""))

    def test_deleted_only_when_explicitly_true(self):
        for value, expected in (("true", True), ("True", True), ("false", False), ("", False)):
            self.assertIs(lib.is_deleted(f"---\nKind: epic\nDeleted: {value}\n---\n"), expected)
        self.assertFalse(lib.is_deleted(lib.page("P")))

    def test_deleted_parent_is_refused(self):
        stem = lib.prefixed_stem("project", "Plan a Garden")
        page = lib.set_properties(lib.page(stem), {"Deleted": "true"})
        folder = lib.placement(self.notes, "project", stem)
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f"{stem}.md").write_text(page, encoding="utf-8")
        self.assertIn("is deleted", lib.resolve_parent(self.vault, "epic", stem)[3])
        self.assertIn("is deleted", lib.resolve_parent(self.vault, "epic", "Plan a Garden")[3])

    def test_every_view_must_handle_the_flag(self):
        fixed = lib.base_yaml() + "\n  - type: table\n    name: Fixed\n"
        self.assertEqual(lib.validate_base(fixed), ["view ignores the Deleted flag: Fixed"])


class TestOwner(TempVaultTestCase):
    def setUp(self):
        super().setUp()
        self.members = self.vault / "people" / "members"
        self.members.mkdir(parents=True)

    def member(self, name, frontmatter="Category: wiki"):
        (self.members / f"{name}.md").write_text(f"---\n{frontmatter}\n---\n", encoding="utf-8")

    def test_name_links_to_the_member_page_with_the_given_label(self):
        self.member("alice-martin")
        self.member("zoe")
        for name, expected in (("Alice Martin", "[[alice-martin|Alice Martin]]"),
                               ("ALICE MARTIN", "[[alice-martin|ALICE MARTIN]]"),
                               ("Zoé", "[[zoe|Zoé]]"), ("Alice", "Alice"), ("", ""),
                               ("[[zoe|Z]]", "[[zoe|Z]]"), ("a|b", "a|b")):
            self.assertEqual(lib.owner_value(name, self.notes), expected)

    def test_alias_then_scoped_page_and_ambiguity(self):
        self.member("bob-ref-garden")
        self.assertEqual(lib.owner_value("Bob", self.notes), "[[bob-ref-garden|Bob]]")
        self.member("robert", "Aliases: [Bob, bobby]")
        self.assertEqual(lib.owner_value("Bob", self.notes), "[[robert|Bob]]")
        self.member("bobby-tables", "Aliases:\n  - \"Bob\"\nTags: [Carol]")
        self.assertEqual(lib.owner_value("Bob", self.notes), "Bob")
        self.assertEqual(lib.owner_value("Carol", self.notes), "Carol")
        self.member("bob")
        self.assertEqual(lib.owner_value("Bob", self.notes), "[[bob|Bob]]")

    def test_search_stays_in_the_repository(self):
        self.member("alice")
        (self.notes / ".git").mkdir()
        self.assertEqual(lib.owner_value("Alice", self.notes), "Alice")

    def test_label_reads_back(self):
        for value, expected in (('"[[alice-martin|Alice Martin]]"', "Alice Martin"),
                                ('"[[al|Alice \\"Al\\" M]]"', 'Alice "Al" M'),
                                ('"[[people/Alice]]"', "Alice"), ('"Ops/Build"', "Ops/Build"),
                                ("Alice", "Alice"), ('""', ""), ("", "")):
            self.assertEqual(lib.label_of(f"---\nOwner: {value}\n---\n", "Owner"), expected)

    def test_create_and_set_write_the_link(self):
        self.member("alice")
        common = ["--vault", str(self.vault)]
        with redirect_stdout(StringIO()):
            orch.main(["P", "--owner", "Alice", "--notes-dir", "projects", *common])
            created = (self.notes / "initiative-p" / "initiative-p.md").read_text(encoding="utf-8")
            orch.main(["P", "--set", "Owner=Nobody", *common])
            # the app narrows --vault to the notes folder: members are still found
            orch.main(["P", "--set", "Owner=ALICE", "--vault", str(self.notes)])
        self.assertIn('\nOwner: "[[alice|Alice]]"\n', created)
        self.assertIn('\nOwner: "[[alice|ALICE]]"\n',
                      (self.notes / "initiative-p" / "initiative-p.md").read_text(encoding="utf-8"))


class TestOrchestrator(TempVaultTestCase):
    def run_main(self, *argv):
        out, err = StringIO(), StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = orch.main(list(argv))
        return code, out.getvalue()

    def test_scaffold_creates_base_and_pages(self):
        code, out = self.run_main("Plan a Garden", "Paint a Fence",
                                  "--vault", str(self.vault), "--notes-dir", "projects",
                                  "--base-name", "pm", "--json")
        self.assertEqual(code, 0)
        report = json.loads(out)
        statuses = [r["status"] for r in report["results"]]
        self.assertIn("base-written", statuses)
        self.assertEqual(statuses.count("written"), 2)
        self.assertTrue((self.notes / "pm.base").exists())
        self.assertTrue((self.notes / "initiative-plan-a-garden"
                         / "initiative-plan-a-garden.md").exists())
        self.assertTrue((self.notes / "initiative-paint-a-fence"
                         / "initiative-paint-a-fence.md").exists())

    def test_second_run_skips_without_force(self):
        self.run_main("Plan a Garden", "--vault", str(self.vault), "--notes-dir", "projects", "--json")
        page = (self.notes / "initiative-plan-a-garden" / "initiative-plan-a-garden.md")
        before = page.read_text(encoding="utf-8")
        code, out = self.run_main("Plan a Garden", "--vault", str(self.vault), "--notes-dir", "projects", "--json")
        report = json.loads(out)
        result = next(r for r in report["results"] if r.get("name") == "initiative-plan-a-garden")
        self.assertEqual(result["status"], "skipped-exists")
        self.assertEqual(page.read_text(encoding="utf-8"), before)

    def test_force_rewrites(self):
        self.run_main("Plan a Garden", "--vault", str(self.vault), "--notes-dir", "projects", "--json")
        code, out = self.run_main("Plan a Garden", "--vault", str(self.vault), "--notes-dir", "projects", "--force", "--json")
        page = next(r for r in json.loads(out)["results"] if r.get("name") == "initiative-plan-a-garden")
        self.assertEqual(page["status"], "written")

    def test_full_hierarchy_places_every_kind(self):
        self.run_main("Plan a Garden", "--vault", str(self.vault), "--notes-dir", "projects")
        self.run_main("Raised Beds", "--kind", "epic", "--parent", "Plan a Garden",
                      "--vault", str(self.vault), "--notes-dir", "projects")
        self.run_main("Build the First Bed", "--kind", "story", "--parent", "Raised Beds",
                      "--vault", str(self.vault), "--notes-dir", "projects")
        code, _ = self.run_main("Buy Planks", "--kind", "task", "--parent", "Build the First Bed",
                                "--vault", str(self.vault), "--notes-dir", "projects")
        self.assertEqual(code, 0)
        epic_dir = self.notes / "epic-raised-beds"
        ini_dir = self.notes / "initiative-plan-a-garden"
        self.assertTrue((epic_dir / "epic-raised-beds.md").exists())
        self.assertTrue((epic_dir / "story-build-the-first-bed.md").exists())
        self.assertTrue((epic_dir / "task-buy-planks.md").exists())
        story = (epic_dir / "story-build-the-first-bed.md").read_text(encoding="utf-8")
        self.assertIn('Parent: "[[epic-raised-beds|Raised Beds]]"', story)
        self.assertIn('Project: "[[initiative-plan-a-garden|Plan a Garden]]"', story)
        self.assertTrue((ini_dir / "initiative-plan-a-garden.md").exists())

    def test_story_without_epic_lands_in_the_initiative_folder(self):
        self.run_main("Plan a Garden", "--vault", str(self.vault), "--notes-dir", "projects")
        code, _ = self.run_main("Side Quest", "--kind", "story", "--parent", "Plan a Garden",
                                "--vault", str(self.vault), "--notes-dir", "projects")
        self.assertEqual(code, 0)
        self.assertTrue((self.notes / "initiative-plan-a-garden"
                         / "story-side-quest.md").exists())

    def test_product_line_places_the_project_in_product_folder(self):
        code, out = self.run_main("Plan a Garden", "--product-line", "Seeds",
                                  "--vault", str(self.vault), "--notes-dir", "projects", "--json")
        self.assertEqual(code, 0)
        result = next(r for r in json.loads(out)["results"] if r.get("name") == "initiative-plan-a-garden")
        self.assertEqual(result["status"], "written")
        self.assertTrue((self.notes / "product-seeds"
                         / "initiative-plan-a-garden.md").exists())

    def test_sprint_on_stories_and_bugs(self):
        # leader-control-center spec 013 AC-11: Sprint on story and bug pages
        common = ("--vault", str(self.vault), "--notes-dir", "projects")

        def text(stem):
            return next(self.vault.rglob(f"{stem}.md")).read_text(encoding="utf-8")

        self.run_main("Plan a Garden", *common)
        self.run_main("Raised Beds", "--kind", "epic", "--parent", "Plan a Garden", *common)
        self.run_main("Dig", "--kind", "story", "--parent", "Raised Beds",
                      "--with", "Sprint=Sprint 12: [Spring]", *common)
        self.run_main("Weeds", "--kind", "bug", "--parent", "Raised Beds", *common)
        self.assertEqual(lib.property_of(text("story-dig"), "Sprint"), "Sprint 12: [Spring]")
        self.assertIn("\nSprint:\n", text("bug-weeds"))
        self.assertNotIn("Sprint:", text("epic-raised-beds"))
        self.assertNotIn("Sprint:", text("initiative-plan-a-garden"))
        keys = [l.split(":")[0] for l in lib.frontmatter_block_of(text("story-dig")).splitlines()]
        self.assertEqual(keys[keys.index("Due-date") + 1], "Sprint")
        code, _ = self.run_main("story-dig", "--set", "Sprint=Sprint 13", "--vault", str(self.vault))
        self.assertEqual(code, 0)
        self.assertEqual(lib.property_of(text("story-dig"), "Sprint"), "Sprint 13")
        for name in ("project-base.md", "embed-base.md"):
            yaml_text = lib.base_yaml(name)
            view = "Stories & Bugs" if name == "project-base.md" else "Embedded Stories"
            section = yaml_text.split(f"name: {view}\n")[1].split("  - type:")[0]
            self.assertIn("      - Sprint\n", section, name)

    def test_product_is_written_inherited_and_changed(self):
        (self.vault / ".obsidian").mkdir()
        (self.vault / "Product - Seeds.md").write_text("# Seeds\n", encoding="utf-8")
        common = ("--vault", str(self.vault), "--notes-dir", "projects")

        def text(stem):
            return next(self.vault.rglob(f"{stem}.md")).read_text(encoding="utf-8")

        self.run_main("Plan a Garden", "--product-line", "Seeds", *common)
        self.run_main("Raised Beds", "--kind", "epic", "--parent", "Plan a Garden", *common)
        self.run_main("Dig, then Rest", "--kind", "story", "--parent", "Raised Beds",
                      "--product-line", "Tools, Hand", "--product-line", "Seeds", *common)
        for stem in ("initiative-plan-a-garden", "epic-raised-beds"):
            self.assertIn('Product: ["[[Product - Seeds|Seeds]]"]\n', text(stem))
            self.assertIn("Tags: [project/active/seeds]\n", text(stem))
        # an epic keeps its own folder: only a project is placed by product
        self.assertTrue((self.notes / "epic-raised-beds" / "epic-raised-beds.md").exists())
        story = "story-dig-then-rest"
        self.assertEqual(lib.products_of(text(story)), ["Tools, Hand", "Seeds"])
        self.run_main(story, "--set", "Product=Paths", "--set", "Product=Seeds",
                      "--vault", str(self.vault))
        self.assertEqual(lib.products_of(text(story)), ["Paths", "Seeds"])
        self.run_main(story, "--set", "Product=", "--vault", str(self.vault))
        self.assertEqual(lib.products_of(text(story)), [])
        self.assertIn("Product: []\n", text(story))

    def test_products_read_every_way_they_are_written(self):
        for value, want in {
            "[]": [], "": [], "Seeds": ["Seeds"], "[Seeds, Paths]": ["Seeds", "Paths"],
            "[]              # product line note(s)": [],
            '["[[wiki/Product - Seeds]]", "A, B"]': ["Seeds", "A, B"],
            "[[Seeds|My Seeds]]": ["My Seeds"], "C# Tools": ["C# Tools"],
            '\n  - "[[Product - Seeds]]"\n  - Paths': ["Seeds", "Paths"],
        }.items():
            with self.subTest(value=value):
                self.assertEqual(lib.products_of(f"---\nProduct: {value}\nDomain: [x]\n---\n"), want)

    def test_owner_is_written_on_create_for_every_kind(self):
        parent = {"epic": "Plan a Garden", "story": "Raised Beds", "bug": "Raised Beds",
                  "task": "Build the First Bed"}
        self.run_main("Plan a Garden", "--vault", str(self.vault), "--notes-dir", "projects")
        self.run_main("Raised Beds", "--kind", "epic", "--parent", "Plan a Garden",
                      "--vault", str(self.vault), "--notes-dir", "projects")
        self.run_main("Build the First Bed", "--kind", "story", "--parent", "Raised Beds",
                      "--vault", str(self.vault), "--notes-dir", "projects")
        for kind in lib.PAGE_TEMPLATES:
            up = ["--parent", parent[kind]] if kind in parent else []
            code, _ = self.run_main(f"A {kind}", "--kind", kind, *up, "--owner", 'Alice "Al" O\'Neil',
                                    "--vault", str(self.vault), "--notes-dir", "projects")
            stem = lib.prefixed_stem(kind, f"A {kind}")
            path = next(p for p in self.notes.rglob(f"{stem}.md"))
            text = path.read_text(encoding="utf-8")
            self.assertEqual((code, lib.property_of(text, "Owner")), (0, 'Alice "Al" O\'Neil'), kind)
        self.assertEqual(lib.page("P", owner=" "), lib.page("P"))

    def test_dry_run_writes_nothing(self):
        code, out = self.run_main("Plan a Garden", "--vault", str(self.vault), "--notes-dir", "projects", "--dry-run", "--json")
        self.assertEqual(code, 0)
        self.assertEqual(list(self.notes.glob("*.md")), [])
        self.assertEqual(list(self.notes.glob("*.base")), [])
        page = next(r for r in json.loads(out)["results"] if r.get("name") == "initiative-plan-a-garden")
        self.assertEqual(page["path"], str(self.notes / "initiative-plan-a-garden"
                                           / "initiative-plan-a-garden.md"))

    def test_change_and_delete_an_existing_page(self):
        (self.vault / "raw.md").write_bytes(b"\x80 not text")  # unrelated files are not read
        stem = lib.prefixed_stem("epic", "Raised Beds")
        path = self.notes / stem / f"{stem}.md"
        path.parent.mkdir()
        path.write_text("---\nKind: epic\nStatus: unstarted\n---\nbody\n", encoding="utf-8")
        common = ("--vault", str(self.vault), "--json")

        def status(*argv):
            code, out = self.run_main("Raised Beds", *argv, *common)
            return code, json.loads(out)["results"][0]["status"]

        self.assertEqual(status("--set", "Status=blocked", "--dry-run"), (0, "dry-run"))
        self.assertIn("Status: unstarted", path.read_text(encoding="utf-8"))
        self.assertEqual(status("--set", "Status=blocked"), (0, "modified"))
        self.assertEqual(status("--set", "Status=blocked"), (0, "unchanged"))
        self.assertEqual(status("--delete", "--kind", "story"), (1, "error"))
        self.assertEqual(status("--delete"), (0, "deleted"))
        self.assertEqual(status("--delete"), (0, "unchanged"))
        self.assertRegex(path.read_text(encoding="utf-8"),
                         r"^---\nKind: epic\nStatus: 2-Blocked\nLast Updated: [\d-]+\nDeleted: true\n---\nbody\n$")
        self.assertEqual(list(self.vault.rglob("*.base")), [])

    def test_missing_or_ambiguous_page_is_an_error(self):
        code, _ = self.run_main("Nope", "--delete", "--vault", str(self.vault))
        self.assertEqual(code, 1)
        for folder in ("a", "b", ".trash"):
            (self.notes / folder).mkdir()
            (self.notes / folder / "Twin.md").write_text("---\nKind: epic\n---\n", encoding="utf-8")
        code, out = self.run_main("Twin", "--delete", "--vault", str(self.vault))
        self.assertEqual(code, 1)
        self.assertIn("2 pages", out)

    def test_bad_change_arguments_exit_2(self):
        for argv in (["--delete"], ["P", "--set", "Status"], ["P", "--set", "Kind=epic"],
                     ["P", "--delete", "--set", "Status=blocked"], ["P", "--delete", "--force"],
                     ["P", "--set", "Status=blocked", "--owner", "Alice"]):
            with self.assertRaises(SystemExit) as caught, redirect_stderr(StringIO()):
                self.run_main(*argv, "--vault", str(self.vault))
            self.assertEqual(caught.exception.code, 2)

    def test_error_on_empty_name(self):
        code, out = self.run_main('  ///  ', "--vault", str(self.vault), "--notes-dir", "projects", "--json")
        self.assertEqual(code, 1)
        report = json.loads(out)
        self.assertTrue(any(r["status"] == "error" for r in report["results"]))

    def test_vault_scan_counts_kind_notes(self):
        self.run_main("Plan a Garden", "--vault", str(self.vault), "--notes-dir", "projects", "--json")
        code, out = self.run_main("Plan a Garden", "--vault", str(self.vault), "--notes-dir", "projects", "--json")
        scan = next(r for r in json.loads(out)["results"] if r["name"] == "vault-scan")
        self.assertEqual(scan["kind_notes"], 1)


class TestLabels(TempVaultTestCase):
    def run_json(self, *argv):
        with redirect_stdout(StringIO()) as out:
            code = orch.main([*argv, "--vault", str(self.vault), "--notes-dir", "projects", "--json"])
        return code, json.loads(out.getvalue())["results"]

    def old(self, name, kind, parent="", **props):
        lines = [f"Kind: {kind}", *([f'Parent: "[[{parent}]]"'] if parent else []),
                 *(f"{k}: {v}" for k, v in props.items())]
        path = self.notes / f"{name}.md"
        path.write_text("---\n" + "\n".join(lines) + f"\n---\n\n# {name}\n", encoding="utf-8")
        return path

    def test_values_are_read_as_label_code_or_alias(self):
        for value in ("9-Approved", "approved", "Completed", " COMPLETED "):
            self.assertEqual(lib.code_of("Status", value), "approved")
        for value in ("5-Done", "done"):
            self.assertEqual(lib.code_of("Status", value), "dev-done")
        self.assertEqual(lib.code_of("Priority", "P0"), "p0")
        self.assertEqual(lib.code_of("Kind", "11-Story"), "story")
        self.assertEqual(lib.code_of("Status", "someday"), "")

    def test_a_value_with_two_meanings_is_named(self):
        path = self.vault / "labels.json"
        path.write_text(json.dumps({"Status": {
            "a": {"label": "1-A", "aliases": ["same"]}, "b": {"label": "Same"}}}), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Status 'Same' stands for both 'a' and 'b'"):
            lib.read_labels(path)

    def test_set_writes_the_label_and_refuses_the_unknown(self):
        self.assertEqual(lib.property_line("Status", "in progress"), ("3-In progress", ""))
        self.assertEqual(lib.property_line("Priority", "p4"), ("P4-Lowest", ""))
        self.assertIn("0-Idea", lib.property_line("Status", "someday")[1])

    def test_base_filters_hold_the_labels(self):
        for template in ("project-base.md", "embed-base.md"):
            text = lib.base_yaml(template)
            used = {(k, v) for k, v in re.findall(r'(Kind|Status)\.contains\("([^"]*)"\)', text)}
            self.assertTrue(used)
            for key, value in used:
                self.assertIn(value, lib.LABELS[key].values())

    def test_complete_page_in_one_run(self):
        self.run_json("Plan a Garden")
        code, results = self.run_json(
            "Dig ref 7", "--title", "Dig", "--kind", "story", "--parent", "Plan a Garden",
            "--with", "Status=approved", "--with", "Priority=P0", "--with", "Due-date=2027-01-31",
            "--with", 'Description=Say "hi": #1', "--with", "Ref link=https://t.example.com/7")
        self.assertEqual(code, 0)
        page = next(r for r in results if r["status"] == "written")
        self.assertEqual(page["name"], "story-dig-ref-7")
        text = Path(page["path"]).read_text(encoding="utf-8")
        self.assertEqual(lib.title_of(text), "Dig")
        self.assertEqual([lib.property_of(text, k) for k in
                          ("Status", "Priority", "Due-date", "Description", "Ref link")],
                         ["9-Approved", "P0-Critical", "2027-01-31", 'Say "hi": #1',
                          "https://t.example.com/7"])
        for bad in (["--with", "Owner=Alice"], ["--with", "Kind=epic"], ["--with", "Status=x"]):
            with self.assertRaises(SystemExit), redirect_stderr(StringIO()):
                self.run_json("X", *bad)

    def test_title_changes_the_heading_only(self):
        self.run_json("Plan a Garden")
        path = self.notes / "initiative-plan-a-garden" / "initiative-plan-a-garden.md"
        with redirect_stdout(StringIO()):
            orch.main(["Plan a Garden", "--set", "Title=A Garden", "--vault", str(self.vault)])
        self.assertEqual(lib.title_of(path.read_text(encoding="utf-8")), "A Garden")
        self.assertEqual(lib.set_title("---\nA: 1\n---\ntext\n", "T"), "---\nA: 1\n---\n\n# T\ntext\n")

    def test_children_go_to_the_folder_of_their_epic(self):
        self.old("Garden", "project")
        self.old("Raised Beds", "epic", "Garden")  # lies in the notes folder itself
        for argv in (("Dig", "--kind", "story", "--parent", "Raised Beds"),
                     ("Buy Spade", "--kind", "task", "--parent", "Dig"),
                     ("Fence", "--kind", "story", "--parent", "Garden")):
            self.assertEqual(self.run_json(*argv)[0], 0)
        found = {str(p.relative_to(self.notes)) for p in self.notes.rglob("*-*.md")}
        self.assertEqual(found, {"epic-raised-beds/story-dig.md", "epic-raised-beds/task-buy-spade.md",
                                 "initiative-garden/story-fence.md"})
        # an epic note kept in its initiative's folder
        epic = self.notes / "initiative-garden" / "Paths.md"
        epic.write_text('---\nKind: epic\nParent: "[[Garden]]"\n---\n', encoding="utf-8")
        self.run_json("Pave", "--kind", "bug", "--parent", "Paths")
        self.assertTrue((self.notes / "epic-paths" / "bug-pave.md").is_file())

    def test_convert_updates_labels_folders_and_bases_once(self):
        self.old("Garden", "project", Status="in progress", Priority="high")
        self.old("Beds", "epic", "Garden", Status="backlog")
        self.old("Dig", "story", "Beds", Status="completed")
        self.old("Buy", "task", "Dig", Status="someday")
        self.old("Fence", "story", "Garden")
        (self.notes / "pm.base").write_text('- Kind.contains("story")\n- mine\n', encoding="utf-8")
        before = {p: p.read_bytes() for p in self.notes.rglob("*.*")}
        code, planned = self.run_json("--convert", "--dry-run")
        self.assertEqual((code, {r["status"] for r in planned}), (0, {"dry-run"}))
        self.assertEqual({p: p.read_bytes() for p in self.notes.rglob("*.*")}, before)

        code, done = self.run_json("--convert")
        self.assertEqual([r["path"] for r in done], [r["path"] for r in planned])
        self.assertEqual({str(p.relative_to(self.notes)) for p in self.notes.rglob("*.*")}, {
            "initiative-garden/Garden.md", "initiative-garden/Fence.md", "epic-beds/Beds.md",
            "epic-beds/Dig.md", "epic-beds/Buy.md", "pm.base"})
        garden = (self.notes / "initiative-garden/Garden.md").read_text(encoding="utf-8")
        self.assertIn("Kind: 0-Project\nStatus: 3-In progress\nPriority: P1-High\n", garden)
        self.assertIn("Status: 9-Approved", (self.notes / "epic-beds/Dig.md").read_text(encoding="utf-8"))
        buy = next(r for r in done if r["name"] == "Buy")
        self.assertIn("Status: someday", buy["detail"])
        self.assertEqual((self.notes / "pm.base").read_text(encoding="utf-8"),
                         '- Kind.contains("11-Story")\n- mine\n')
        self.assertEqual({r["status"] for r in self.run_json("--convert")[1]}, {"unchanged"})

    def workspace(self, folder, name="garden", category="workspace"):
        page = folder / f"workspace-{name}.md"
        page.write_text(f"---\nCategory: {category}\n---\n\n# Workspace {name.title()}\n",
                        encoding="utf-8")
        return page

    def test_a_project_links_to_its_workspace_page(self):
        self.workspace(self.vault)
        self.run_json("Plan a Garden")
        text = next(self.notes.rglob("initiative-plan-a-garden.md")).read_text(encoding="utf-8")
        self.assertIn('\nParent: "[[workspace-garden|Workspace Garden]]"\n', text)
        self.assertIn('\nProject: "[[initiative-plan-a-garden|Plan a Garden]]"\n', text)
        # its children keep the project as parent
        self.run_json("Beds", "--kind", "epic", "--parent", "Plan a Garden")
        epic = next(self.notes.rglob("epic-beds.md")).read_text(encoding="utf-8")
        self.assertIn('\nParent: "[[initiative-plan-a-garden|Plan a Garden]]"\n', epic)

    def test_workspace_page_search_stops_at_its_boundary(self):
        root = self.vault / "area"
        projects = root / "vault" / "projects"
        projects.mkdir(parents=True)
        self.workspace(self.vault, "outer")
        (root / "vault" / ".obsidian").mkdir()
        self.assertIsNone(lib.workspace_page(projects))  # one above the vault's holder
        mine = self.workspace(root, "area")
        self.assertEqual(lib.workspace_page(projects), mine.resolve())
        self.workspace(root, "other", category="wiki")  # not a workspace page
        self.assertEqual(lib.workspace_page(projects), mine.resolve())
        self.workspace(root, "second")
        self.assertIsNone(lib.workspace_page(projects))  # two: no guess
        mine.unlink()
        (root / "workspace-second.md").unlink()
        (root / ".git").mkdir()
        self.assertIsNone(lib.workspace_page(projects))

    def test_parent_of_a_project_can_be_named(self):
        (self.vault / "far").mkdir()
        self.workspace(self.vault / "far")
        for name, parent in (("One", "garden"), ("Two", "workspace-garden")):
            self.assertEqual(self.run_json(name, "--parent", parent)[0], 0)
            text = next(self.notes.rglob(f"initiative-{name.lower()}.md")).read_text(encoding="utf-8")
            self.assertEqual(lib.property_of(text, "Parent"), "workspace-garden")
        code, results = self.run_json("Three", "--parent", "nowhere")
        self.assertEqual((code, results[0]["status"]), (1, "error"))
        self.assertEqual(list(self.notes.rglob("initiative-three.md")), [])

    def test_convert_links_projects_without_a_parent(self):
        self.workspace(self.vault)
        self.old("Garden", "project")
        self.old("Fence", "project", "Garden")  # has one: kept
        self.run_json("--convert")
        parents = {p.stem: lib.property_of(p.read_text(encoding="utf-8"), "Parent")
                   for p in self.notes.rglob("*.md")}
        self.assertEqual(parents, {"Garden": "workspace-garden", "Fence": "Garden"})
        self.assertEqual({r["status"] for r in self.run_json("--convert")[1]}, {"unchanged"})

    def test_portfolio_page_off_the_convention_is_reported(self):
        (self.vault / "Home.md").write_text("# Home\n", encoding="utf-8")
        self.workspace(self.vault)
        results = self.run_json("--portfolio", "Home.md", "--portfolio", "workspace-garden.md")[1]
        trackers = [r for r in results if r["name"] == "portfolio tracker"]
        self.assertEqual([r["status"] for r in trackers], ["tracker-written"] * 2)
        self.assertEqual(["detail" in r for r in trackers], [True, False])

    def test_convert_never_overwrites(self):
        self.old("Garden", "project")
        taken = self.notes / "initiative-garden" / "Garden.md"
        taken.parent.mkdir()
        taken.write_text("mine", encoding="utf-8")
        code, results = self.run_json("--convert")
        self.assertEqual((code, results[0]["status"]), (1, "error"))
        self.assertEqual(taken.read_text(encoding="utf-8"), "mine")

    def test_a_base_on_older_labels_is_reported(self):
        (self.notes / "project management.base").write_text('- Kind.contains("epic")\n', encoding="utf-8")
        base = self.run_json("Plan a Garden")[1][0]
        self.assertEqual(base["status"], "base-exists")
        self.assertIn("--convert", base["detail"])


if __name__ == "__main__":
    unittest.main()
