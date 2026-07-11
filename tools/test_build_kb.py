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

    def test_definition_list_empty_entries_skipped(self):
        # Defect: an empty <dd> (common MediaWiki pattern: <dd></dd> as a
        # spacer before the real <dd>) must not emit a stray ": " line.
        out = render("<dl><dd></dd><dd>meaning</dd></dl>")
        self.assertEqual(out, ": meaning")

    def test_definition_list_dropped_entries_skipped(self):
        # A dt/dd carrying a DROP_CLASSES class must be skipped entirely,
        # same as elsewhere in the renderer (latent gap in the dl branch).
        out = render('<dl><dt class="mw-editsection">junk</dt><dt>term</dt>'
                     '<dd class="toc">hidden</dd><dd>meaning</dd></dl>')
        self.assertEqual(out, "**term**\n: meaning")

    def test_dropped_chrome(self):
        out = render('<div class="toc">junk</div><table class="ambox x"><tr><td>notice</td></tr></table><p>kept</p>')
        self.assertEqual(out, "kept")

    def test_image_alt_kept_decoration_dropped(self):
        out = render('<p><img alt="Diplomatic power" src="x.png"> costs <img src="deco.png">5</p>')
        self.assertEqual(out, "Diplomatic power costs 5")

    def test_prose_angle_brackets_escaped(self):
        # <int>-style placeholders arrive as &lt;int&gt; text nodes; re-escape so
        # they aren't swallowed as HTML tags and don't trip the leftover-tag gate.
        out = render("<p>Set the value to &lt;int&gt; and the tag to &lt;Country tag&gt;.</p>")
        self.assertEqual(out, "Set the value to &lt;int&gt; and the tag to &lt;Country tag&gt;.")

    def test_inline_code_keeps_literal_angle_brackets(self):
        # Inside <code> the content is verbatim (backticks), so escaping must NOT
        # apply there — the placeholder stays a literal `<int>`.
        out = render("<p>Use <code>value = &lt;int&gt;</code> here.</p>")
        self.assertEqual(out, "Use `value = <int>` here.")

    def test_embedvideo_consent_dropped(self):
        # EmbedVideo YouTube consent junk is dropped via the embedvideo wrapper class.
        out = render('<p>Intro.</p><div class="embedvideo mw-halign-right">'
                     '<div class="embedvideo-consent">Load video YouTube might collect '
                     'personal data. ContinueDismiss</div></div><p>Outro.</p>')
        self.assertEqual(out, "Intro.\n\nOutro.")
        self.assertNotIn("YouTube", out)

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

class TableFixTest(unittest.TestCase):
    def test_nested_table_own_rows_only(self):
        # Defect 1: rows belonging to a nested <table> must not leak into the outer table.
        ctx = B.Ctx()
        root = B.parse_html('<table class="wikitable"><tr><th>H1</th><th>H2</th></tr>'
                            '<tr><td>outer1</td><td><table><tr><td>inner1</td></tr></table></td></tr></table>')
        out = B.render_blocks(root, ctx).strip()
        self.assertEqual(out, "| H1 | H2 |\n| --- | --- |\n| outer1 | inner1 |")
        self.assertEqual((ctx.rows_in, ctx.rows_out), (2, 2))

    def test_dropped_table_in_cell_no_leak(self):
        # Defect 2: a dropped (e.g. ambox) table nested in a cell must not contribute rows.
        ctx = B.Ctx()
        root = B.parse_html('<table class="wikitable"><tr><th>H</th></tr>'
                            '<tr><td><table class="ambox x"><tr><td>hidden notice</td></tr></table></td></tr></table>')
        out = B.render_blocks(root, ctx).strip()
        self.assertEqual(out, "| H |\n| --- |\n|  |")
        self.assertNotIn("hidden notice", out)
        self.assertEqual((ctx.rows_in, ctx.rows_out), (2, 2))

    def test_dropped_section_excluded(self):
        # Defect 2 (own-rows collection also applies to a dropped thead/tbody/tfoot section).
        ctx = B.Ctx()
        root = B.parse_html('<table class="wikitable"><tr><th>H</th></tr>'
                            '<tbody class="ambox"><tr><td>hidden</td></tr></tbody></table>')
        out = B.render_blocks(root, ctx).strip()
        self.assertEqual(out, "| H |\n| --- |")
        self.assertNotIn("hidden", out)
        self.assertEqual((ctx.rows_in, ctx.rows_out), (1, 1))

    def test_rowspan_expansion(self):
        # Defect 3a: rowspan cells replicate into spanned rows at the correct column.
        ctx = B.Ctx()
        root = B.parse_html('<table class="wikitable"><tr><th>A</th><th>B</th></tr>'
                            '<tr><td rowspan="2">span</td><td>one</td></tr><tr><td>two</td></tr></table>')
        out = B.render_blocks(root, ctx).strip()
        self.assertEqual(out, "| A | B |\n| --- | --- |\n| span | one |\n| span | two |")
        self.assertEqual((ctx.rows_in, ctx.rows_out), (3, 3))

    def test_caption_rendered_as_bold_line(self):
        # Defect 3b: non-empty caption emits as a bold line above the table.
        out = render('<table class="wikitable"><caption>Gimp Export Settings</caption>'
                     '<tr><th>H</th></tr><tr><td>x</td></tr></table>')
        self.assertEqual(out, "**Gimp Export Settings**\n\n| H |\n| --- |\n| x |")

    def test_empty_caption_emits_nothing(self):
        # Defect 3b: whitespace-only caption must not add stray output.
        out = render('<table class="wikitable"><caption>   </caption>'
                     '<tr><th>H</th></tr><tr><td>x</td></tr></table>')
        self.assertEqual(out, "| H |\n| --- |\n| x |")

MANIFEST = {
    "Estate modding": {"file": "mechanics/estate-modding.md", "category": "mechanics", "description": "d"},
    "Triggers": {"file": "scripting/triggers.md", "category": "scripting", "description": "d"},
}

class LinkTest(unittest.TestCase):
    def _render(self, html):
        root = B.parse_html(html)
        ctx = B.Ctx(MANIFEST, current_file="scripting/triggers.md")
        return B.render_blocks(root, ctx).strip()

    def test_known_page_link_relative(self):
        out = self._render('<p>See <a href="https://eu4.paradoxwikis.com/Estate_modding">estates</a>.</p>')
        self.assertEqual(out, "See [estates](../mechanics/estate-modding.md).")

    def test_same_dir_link(self):
        ctx_html = '<p><a href="https://eu4.paradoxwikis.com/Triggers">Triggers</a></p>'
        self.assertEqual(self._render(ctx_html), "[Triggers](triggers.md)")

    def test_unknown_link_becomes_text(self):
        out = self._render('<p><a href="https://eu4.paradoxwikis.com/Missions">missions</a></p>')
        self.assertEqual(out, "missions")

    def test_fragment_stripped(self):
        out = self._render('<p><a href="https://eu4.paradoxwikis.com/Estate_modding#Agendas">agendas</a></p>')
        self.assertEqual(out, "[agendas](../mechanics/estate-modding.md)")

class PageTest(unittest.TestCase):
    def test_full_page_assembly(self):
        html = ('<html><body><div id="mw-content-text" class="x"><div class="mw-parser-output">'
                '<p>Intro text.</p><h2><span class="mw-headline">Usage</span></h2><pre>a = b</pre>'
                '</div></div><div class="printfooter">junk</div></body></html>')
        md, ctx = B.convert_mediawiki_page(html, "Estate modding", MANIFEST)
        self.assertIn("---\ntitle: Estate modding\n", md)
        self.assertIn("source: https://eu4.paradoxwikis.com/Estate_modding", md)
        self.assertIn("category: mechanics", md)
        self.assertIn("Intro text.", md)
        self.assertIn("## Usage", md)
        self.assertNotIn("junk", md)
        self.assertEqual(ctx.pre_in, 1)

FORUM_MANIFEST = {"Forum list": {"file": "scripting/forum-list.md", "category": "scripting", "description": "d"}}

class ForumTest(unittest.TestCase):
    def test_first_post_only(self):
        html = ('<html><body>'
                '<article class="message message-threadStarterPost message--post message--thfeature_firstPost js-post">'
                '<article class="message-body js-selectToQuote"><div class="bbWrapper">'
                '<b>Effects list</b><br>add_adm_power</div></article></article>'
                '<article class="message message--post js-post">'
                '<article class="message-body js-selectToQuote"><div class="bbWrapper">'
                'thanks, great list!</div></article></article>'
                '</body></html>')
        md, ctx = B.convert_forum_page(html, "Forum list", FORUM_MANIFEST)
        self.assertIn("**Effects list**", md)
        self.assertIn("add_adm_power", md)
        self.assertNotIn("great list", md)

class ForumFixTest(unittest.TestCase):
    def test_bare_inline_at_block_level_keeps_formatting(self):
        # Defect 1 root cause: render_blocks must coalesce bare inline children
        # into a paragraph run instead of recursing block-wise and losing markup.
        out = render("<div>x <b>bold</b> y</div>")
        self.assertEqual(out, "x **bold** y")

    def test_forum_pre_becomes_real_fence(self):
        # Defect 1: a <pre> in the first post must fence and increment pre_in,
        # not flatten to a single-backtick span via the inline path.
        html = ('<html><body>'
                '<article class="message message-threadStarterPost message--thfeature_firstPost">'
                '<div class="bbWrapper">intro'
                '<div class="bbCodeBlock-content">'
                '<pre class="bbCodeCode"><code>add_adm_power = 1</code></pre>'
                '</div></div></article></body></html>')
        md, ctx = B.convert_forum_page(html, "Forum list", FORUM_MANIFEST)
        self.assertIn("```\nadd_adm_power = 1\n```", md)
        self.assertEqual(ctx.pre_in, 1)

    def test_xenforo_chrome_dropped_spoiler_content_kept(self):
        # Defect 2: "Spoiler" button + "Code:" title chrome drop; content stays.
        out = render(
            '<div class="bbWrapper">'
            '<div class="bbCodeSpoiler">'
            '<button class="bbCodeSpoiler-button button rippleButton">'
            '<span class="button-text"><span>Spoiler</span></span></button>'
            '<div class="bbCodeSpoiler-content">'
            '<div class="bbCodeBlock bbCodeBlock--spoiler">'
            '<div class="bbCodeBlock bbCodeBlock--screenLimited bbCodeBlock--code">'
            '<div class="bbCodeBlock-title">Code:</div>'
            '<div class="bbCodeBlock-content">'
            '<pre class="bbCodeCode"><code>secret_effect = 1</code></pre>'
            '</div></div></div></div></div></div>')
        self.assertNotIn("Spoiler", out)
        self.assertNotIn("Code:", out)
        self.assertIn("```\nsecret_effect = 1\n```", out)

class QCTest(unittest.TestCase):
    def _qc(self, body, pre_in=0):
        # minimal frontmatter so qc's md.split("---", 2)[2] yields the body
        ctx = B.Ctx()
        ctx.pre_in = pre_in
        return B.qc("t", "---\ntitle: t\n---\n" + body, ctx)

    def test_qc_ignores_placeholder_in_inline_code(self):
        # `<int>` inside an inline code span is verbatim content, not leftover HTML.
        errs = self._qc("Set `value = <int>` to grant power.\n")
        self.assertFalse(any("leftover" in e for e in errs), errs)

    def test_qc_ignores_placeholder_in_fence(self):
        errs = self._qc("```\nvalue = <int>\n```\n", pre_in=1)
        self.assertFalse(any("leftover" in e for e in errs), errs)

    def test_qc_catches_real_leftover_tag_in_prose(self):
        # A genuinely unconverted tag in prose must still trip the gate.
        errs = self._qc('Intro <div class="foo">leaked</div> text.\n')
        self.assertTrue(any("leftover" in e for e in errs), errs)

if __name__ == "__main__":
    unittest.main()
