"""Exercise damaged reader packages without requiring a converter."""
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / '.agents/skills/story-development/scripts'))
from verify_chapters import verify_chapters


class ChapterCheckTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / 'book.epub'
        self.blocks = []
        self.files = {'content.opf': """
          <package xmlns="http://www.idpf.org/2007/opf"><manifest>
          <item id="t" href="text/title_page.xhtml"/>
          <item id="b" href="b.xhtml"/><item id="a" href="a.xhtml"/>
          </manifest><spine><itemref idref="t"/><itemref idref="b"/>
          <itemref idref="a"/></spine></package>""",
          'nav.xhtml': """<navdoc xmlns="http://www.w3.org/1999/xhtml"
          xmlns:epub="http://www.idpf.org/2007/ops"><nav epub:type="toc">
          <a href="b.xhtml#b">B</a><a href="a.xhtml#a">A</a></nav></navdoc>"""}
        for name in 'ba':
            self.blocks.extend([
                {'t': 'Header', 'c': [1, [], [{'t': 'Str', 'c': name.upper()}]]},
                {'t': 'Para', 'c': [{'t': 'Quoted', 'c': [{'t': 'DoubleQuote'},
                    [{'t': 'Emph', 'c': [{'t': 'Str', 'c': 'Come'}]},
                     {'t': 'LineBreak'}, {'t': 'Str', 'c': 'along.'}]]}]},
                {'t': 'HorizontalRule'}])
            self.files[name + '.xhtml'] = f"""
              <html xmlns="http://www.w3.org/1999/xhtml"><body><section id="{name}">
              <h1>{name.upper()}</h1><p>“<em>Come</em><br/>along.”</p><hr/>
              </section></body></html>"""

    def check(self, **changes):
        with zipfile.ZipFile(self.path, 'w') as book:
            for name, text in (self.files | changes).items():
                book.writestr('EPUB/' + name, text)
        return verify_chapters(self.path, self.blocks)

    def test_spine_order_and_formatted_text(self):
        self.assertEqual(self.check(), {'chapters': 2, 'paragraphs': 2, 'scene_breaks': 2})

    def test_bad_content_and_navigation(self):
        for name, old, new, reason in [
                ('a.xhtml', 'along.', 'away.', 'chapter 2 text'),
                ('b.xhtml', '<hr/>', '', 'chapter 1 text'),
                ('a.xhtml', '</body>', '<p>Another.</p></body>', 'one body section'),
                ('nav.xhtml', '#a', '#b', 'contents mismatch'),
                ('content.opf', 'idref="b"', 'idref="a"', 'contents mismatch'),
                ('content.opf', '<itemref idref="a"/>', '', 'title page')]:
            with self.subTest(name=name, old=old), self.assertRaisesRegex(ValueError, reason):
                self.check(**{name: self.files[name].replace(old, new)})

    def test_unsupported_source_fails_closed(self):
        self.blocks.append({'t': 'BlockQuote', 'c': []})
        with self.assertRaisesRegex(ValueError, 'BlockQuote'):
            self.check()
