import unittest
import build_kb as B

def render(html):
    root = B.parse_html(html)
    return B.render_blocks(root, B.Ctx()).strip()

class TreeTest(unittest.TestCase):
    def test_parse_nesting(self):
        root = B.parse_html("<div><p>hi <b>bold</b></p></div>")
        div = root.children[0]
        self.assertEqual(div.tag, "div")
        self.assertEqual(div.children[0].tag, "p")

class BlockTest(unittest.TestCase):
    def test_headings_and_edit_links_stripped(self):
        out = render('<h2><span class="mw-headline">Usage</span>'
                     '<span class="mw-editsection">[edit]</span></h2>')
        self.assertEqual(out, "## Usage")

    def test_paragraph_and_inline_styles(self):
        out = render("<p>Use <b>bold</b> and <i>italic</i> and <code>x = 1</code>.</p>")
        self.assertEqual(out, "Use **bold** and *italic* and `x = 1`.")

    def test_pre_becomes_fenced_block(self):
        out = render("<pre>country_event = {\n    id = mymod.1\n}</pre>")
        self.assertEqual(out, "```\ncountry_event = {\n    id = mymod.1\n}\n```")

    def test_nested_lists(self):
        out = render("<ul><li>one<ul><li>sub</li></ul></li><li>two</li></ul>")
        self.assertEqual(out, "- one\n  - sub\n- two")

    def test_definition_list(self):
        out = render("<dl><dt>term</dt><dd>meaning</dd></dl>")
        self.assertEqual(out, "**term**\n: meaning")

    def test_dropped_chrome(self):
        out = render('<div class="toc">junk</div><table class="ambox x"><tr><td>notice</td></tr></table><p>kept</p>')
        self.assertEqual(out, "kept")

    def test_image_alt_kept_decoration_dropped(self):
        out = render('<p><img alt="Diplomatic power" src="x.png"> costs <img src="deco.png">5</p>')
        self.assertEqual(out, "Diplomatic power costs 5")

class TableTest(unittest.TestCase):
    def test_basic_wikitable(self):
        out = render('<table class="wikitable"><tr><th>Name</th><th>Effect</th></tr>'
                     '<tr><td>add_adm_power</td><td>Gives ADM</td></tr></table>')
        self.assertEqual(out, "| Name | Effect |\n| --- | --- |\n| add_adm_power | Gives ADM |")

    def test_cell_linebreaks_and_pipes(self):
        out = render('<table class="wikitable"><tr><th>A</th></tr>'
                     '<tr><td>x = 1<br>y = a|b</td></tr></table>')
        self.assertEqual(out, "| A |\n| --- |\n| x = 1<br>y = a\\|b |")

    def test_colspan_padding(self):
        out = render('<table class="wikitable"><tr><th>A</th><th>B</th></tr>'
                     '<tr><td colspan="2">wide</td></tr></table>')
        self.assertEqual(out, "| A | B |\n| --- | --- |\n| wide |  |")

    def test_row_counters(self):
        ctx = B.Ctx()
        root = B.parse_html('<table class="wikitable"><tbody><tr><th>H</th></tr>'
                            '<tr><td>1</td></tr><tr><td>2</td></tr></tbody></table>')
        B.render_blocks(root, ctx)
        self.assertEqual((ctx.rows_in, ctx.rows_out), (3, 3))

    def test_headerless_table_gets_first_row_as_header(self):
        out = render('<table class="wikitable"><tr><td>a</td><td>b</td></tr>'
                     '<tr><td>c</td><td>d</td></tr></table>')
        self.assertEqual(out, "| a | b |\n| --- | --- |\n| c | d |")

if __name__ == "__main__":
    unittest.main()
