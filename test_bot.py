import os
import string
import tempfile
import unittest

import ads
import rules
import texts
from db import Database

# Some sample messages below are in Uzbek on purpose: the ad filter has rules for Uzbek sentences
# such as "keldim.Su" (no space after the full stop) and "bo'ldi.uz" (apostrophe inside a word).


class Ads(unittest.TestCase):
    def t(self, text, entities=None, buttons=None, allowed=None):
        return ads.check(text, entities or [], buttons or [], allowed or set())

    def test_plain_text(self):
        self.assertEqual(self.t("Assalomu alaykum, narxi 1.5 mln"), (None, []))

    def test_links(self):
        for m in ["kiring t.me/kanal", "https://spam.com", "www.x.ru", "saytimiz arzon.uz da",
                  "TELEGRAM.ME/joinchat/abc", "tg://resolve?domain=x"]:
            self.assertEqual(self.t(m)[0], "link", m)

    def test_hidden_link(self):
        e = [{"type": "text_link", "offset": 0, "length": 3, "url": "https://spam.com"}]
        self.assertEqual(self.t("bos", e)[0], "link")

    def test_person_mention_link_is_not_deleted(self):
        e = [{"type": "text_link", "offset": 0, "length": 3, "url": "tg://user?id=5"}]
        self.assertEqual(self.t("Ali", e)[0], None)

    def test_button(self):
        self.assertEqual(self.t("salom", buttons=["https://x.com"])[0], "link")

    def test_allow_list(self):
        self.assertEqual(self.t("https://shop.shdr.uz/x", allowed={"shdr.uz"})[0], None)
        self.assertEqual(self.t("https://shdr.uz.evil.com", allowed={"shdr.uz"})[0], "link")

    def test_allow_list_bypass_attempts(self):
        for u in ["https://shdr.uz:x@evil.com/", "https://evil.com#.shdr.uz", r"https://evil.com\.shdr.uz",
                  "https://evil.com/?a=shdr.uz"]:
            self.assertEqual(self.t(u, allowed={"shdr.uz"})[0], "link", u)
        self.assertIsNone(self.t("https://SHDR.uz:443/x?a=1", allowed={"shdr.uz"})[0])
        self.assertIsNone(self.t("www.shdr.uz/katalog", allowed={"shdr.uz"})[0])

    def test_url_entity_uppercase_and_other_zones(self):
        for u in ["SPAM.COM", "Spam.com", "kazino.Bet", "spam.top", "wa.me/998901234567", "youtu.be/x", "bit.ly/x"]:
            e = [{"type": "url", "offset": 0, "length": len(u)}]
            self.assertEqual(self.t(u, e)[0], "link", u)

    def test_mention_utf16(self):
        text = "😀 @kanal_nomi ga kiring"
        e = [{"type": "mention", "offset": 3, "length": 11}]
        self.assertEqual(self.t(text, e), (None, ["kanal_nomi"]))

    def test_username_decision(self):
        self.assertTrue(ads.username_is_ad("spam_bot", None))
        self.assertTrue(ads.username_is_ad("kanal", "channel"))
        self.assertFalse(ads.username_is_ad("ali_valiyev", None))

    def test_ordinary_sentence_is_not_a_domain(self):
        for m in ["keldim.Su yo'q", "topdim.Top", "bo'ldi.uz dedi", "1.5 kg", "soat 10.30 da"]:
            self.assertIsNone(self.t(m)[0], m)
        e = [{"type": "url", "offset": 0, "length": 9}]
        self.assertIsNone(self.t("keldim.Su", e)[0])
        self.assertEqual(self.t("arzon.uz", [{"type": "url", "offset": 0, "length": 8}])[0], "link")
        self.assertEqual(self.t("sayt: shop.spam.com/x")[0], "link")

    def test_email_is_not_a_mention(self):
        self.assertEqual(self.t("pochta ali@mail")[1], [])


class Rules(unittest.TestCase):
    def test_change(self):
        c = rules.change
        self.assertEqual(c("left", None, "member", None), "joined")
        self.assertEqual(c("kicked", None, "restricted", True), "joined")
        self.assertEqual(c("member", None, "left", None), "left")
        self.assertEqual(c("member", None, "kicked", None), "left")
        self.assertIsNone(c("member", None, "restricted", True))  # mute
        self.assertIsNone(c("member", None, "administrator", None))
        self.assertEqual(c("restricted", True, "restricted", False), "left")

    def w(self, **kw):
        a = dict(member_id=1, member_is_bot=False, from_id=1, from_is_bot=False, has_link=False,
                 link_created_by_bot=False, link_owner=None, via_request=False)
        a.update(kw)
        return rules.who_invited(**a)

    def test_invite_methods(self):
        self.assertEqual(self.w(from_id=2), (2, "added"))
        self.assertEqual(self.w(), (None, "self"))
        self.assertEqual(self.w(has_link=True, link_created_by_bot=True, link_owner=7), (7, "link"))
        self.assertEqual(self.w(has_link=True, link_owner=7), (None, "other-link"))
        self.assertEqual(self.w(has_link=True, link_created_by_bot=True, link_owner=1), (None, "other-link"))
        self.assertEqual(self.w(from_id=9, via_request=True), (None, "request"))
        self.assertEqual(self.w(member_is_bot=True, from_id=2), (None, "bot"))
        self.assertEqual(self.w(from_id=2, from_is_bot=True), (None, "self"))


class DatabaseTests(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.b = Database(os.path.join(self.d, "data", "t.db"))

    def tearDown(self):
        self.b.c.close()

    def test_counts_and_leaving(self):
        b = self.b
        b.joined(-1, 10, 100, "added")
        b.joined(-1, 11, 100, "link")
        b.joined(-1, 12, 200, "added")
        b.joined(-1, 13, None, "self")
        self.assertEqual(b.top(-1), [(100, 2), (200, 1)])
        self.assertEqual(b.left(-1, 11, "left"), 100)
        self.assertEqual(b.my_count(-1, 100), (1, 1))
        # re-joining is not counted twice
        b.joined(-1, 10, 100, "added")
        b.joined(-1, 10, 100, "added")
        self.assertEqual(b.my_count(-1, 100), (1, 1))
        s = b.stats(-1)
        self.assertEqual((s["present"], s["invited"], s["self"], s["left"]), (3, 2, 1, 1))

    def test_rejoin_cheating(self):
        b = self.b
        b.joined(-1, 10, 100, "added")
        b.left(-1, 10, "left")
        self.assertFalse(b.joined(-1, 10, 200, "link"))  # came back through another link
        self.assertEqual(b.top(-1), [(100, 1)])           # still credited to the first inviter
        # a member who was there before the bot leaves and comes back via a link — credited to nobody
        b.left(-1, 77, "left")
        b.joined(-1, 77, 200, "link")
        self.assertEqual(b.top(-1), [(100, 1)])

    def test_self_invite(self):
        self.b.joined(-1, 5, 5, "added")
        self.assertEqual(self.b.top(-1), [])

    def test_season(self):
        b = self.b
        b.joined(-1, 10, 100, "added")
        new, copy = b.new_season(os.path.join(self.d, "backups"))
        self.assertEqual(new, 2)
        self.assertTrue(os.path.getsize(copy) > 0)
        self.assertTrue(os.path.basename(copy).startswith("season-"))
        self.assertEqual(b.top(-1), [])
        b.left(-1, 10, "left")  # a member from the old season leaving does not break the new count
        self.assertEqual(b.my_count(-1, 100), (0, 0))
        b.joined(-1, 20, 100, "link")
        self.assertEqual(b.top(-1), [(100, 1)])

    def test_group_migration(self):
        b = self.b
        b.set("group_id", -5)
        b.joined(-5, 1, 2, "added")
        b.group_migrated(-5, -1009)
        self.assertEqual(b.group(), -1009)
        self.assertEqual(b.top(-1009), [(2, 1)])


class Texts(unittest.TestCase):
    @staticmethod
    def _fields(s):
        return {f for _, f, _, _ in string.Formatter().parse(s) if f}

    def test_every_key_exists_in_both_languages(self):
        self.assertEqual(set(texts.TEXTS), {"en", "uz"})
        en, uz = texts.TEXTS["en"], texts.TEXTS["uz"]
        self.assertEqual(set(en), set(uz))
        for k in en:
            self.assertTrue(en[k] and uz[k], k)
            self.assertEqual(self._fields(en[k]), self._fields(uz[k]), k)

    def test_language_choice(self):
        self.assertEqual(texts.pick_lang(None), "en")
        self.assertEqual(texts.pick_lang(" UZ "), "uz")
        self.assertEqual(texts.pick_lang("fr"), "en")
        self.assertIn("/reset yes", texts.text("en", "reset_confirm"))
        self.assertIn("/tozalash ha", texts.text("uz", "reset_confirm"))
        self.assertEqual(texts.text("uz", "top_line", place="1.", name="A", count=3), "1. A — <b>3</b> ta")


if __name__ == "__main__":
    unittest.main()
