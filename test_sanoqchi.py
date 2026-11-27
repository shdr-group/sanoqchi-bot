import os
import tempfile
import unittest

import qoidalar
import reklama
from db import Baza


class Reklama(unittest.TestCase):
    def t(self, matn, entities=None, tugma=None, oq=None):
        return reklama.tekshir(matn, entities or [], tugma or [], oq or set())

    def test_oddiy_matn(self):
        self.assertEqual(self.t("Assalomu alaykum, narxi 1.5 mln"), (None, []))

    def test_havolalar(self):
        for m in ["kiring t.me/kanal", "https://spam.com", "www.x.ru", "saytimiz arzon.uz da",
                  "TELEGRAM.ME/joinchat/abc", "tg://resolve?domain=x"]:
            self.assertEqual(self.t(m)[0], "havola", m)

    def test_yashirin_havola(self):
        e = [{"type": "text_link", "offset": 0, "length": 3, "url": "https://spam.com"}]
        self.assertEqual(self.t("bos", e)[0], "havola")

    def test_odam_chaqirish_havolasi_ochmaydi(self):
        e = [{"type": "text_link", "offset": 0, "length": 3, "url": "tg://user?id=5"}]
        self.assertEqual(self.t("Ali", e)[0], None)

    def test_tugma(self):
        self.assertEqual(self.t("salom", tugma=["https://x.com"])[0], "havola")

    def test_oq_royxat(self):
        self.assertEqual(self.t("https://shop.shdr.uz/x", oq={"shdr.uz"})[0], None)
        self.assertEqual(self.t("https://shdr.uz.evil.com", oq={"shdr.uz"})[0], "havola")

    def test_oq_royxatni_aldash(self):
        for u in ["https://shdr.uz:x@evil.com/", "https://evil.com#.shdr.uz", r"https://evil.com\.shdr.uz",
                  "https://evil.com/?a=shdr.uz"]:
            self.assertEqual(self.t(u, oq={"shdr.uz"})[0], "havola", u)
        self.assertIsNone(self.t("https://SHDR.uz:443/x?a=1", oq={"shdr.uz"})[0])
        self.assertIsNone(self.t("www.shdr.uz/katalog", oq={"shdr.uz"})[0])

    def test_entity_havola_katta_harf_va_boshqa_zona(self):
        for u in ["SPAM.COM", "Spam.com", "kazino.Bet", "spam.top", "wa.me/998901234567", "youtu.be/x", "bit.ly/x"]:
            e = [{"type": "url", "offset": 0, "length": len(u)}]
            self.assertEqual(self.t(u, e)[0], "havola", u)

    def test_mention_utf16(self):
        matn = "😀 @kanal_nomi ga kiring"
        e = [{"type": "mention", "offset": 3, "length": 11}]
        self.assertEqual(self.t(matn, e), (None, ["kanal_nomi"]))

    def test_username_qarori(self):
        self.assertTrue(reklama.username_reklamami("spam_bot", None))
        self.assertTrue(reklama.username_reklamami("kanal", "channel"))
        self.assertFalse(reklama.username_reklamami("ali_valiyev", None))

    def test_oddiy_gap_domen_emas(self):
        for m in ["keldim.Su yo'q", "topdim.Top", "bo'ldi.uz dedi", "1.5 kg", "soat 10.30 da"]:
            self.assertIsNone(self.t(m)[0], m)
        e = [{"type": "url", "offset": 0, "length": 9}]
        self.assertIsNone(self.t("keldim.Su", e)[0])
        self.assertEqual(self.t("arzon.uz", [{"type": "url", "offset": 0, "length": 8}])[0], "havola")
        self.assertEqual(self.t("sayt: shop.spam.com/x")[0], "havola")

    def test_email_emas_mention(self):
        self.assertEqual(self.t("pochta ali@mail")[1], [])


class Qoidalar(unittest.TestCase):
    def test_ozgarish(self):
        o = qoidalar.ozgarish
        self.assertEqual(o("left", None, "member", None), "kirdi")
        self.assertEqual(o("kicked", None, "restricted", True), "kirdi")
        self.assertEqual(o("member", None, "left", None), "chiqdi")
        self.assertEqual(o("member", None, "kicked", None), "chiqdi")
        self.assertIsNone(o("member", None, "restricted", True))  # mute
        self.assertIsNone(o("member", None, "administrator", None))
        self.assertEqual(o("restricted", True, "restricted", False), "chiqdi")

    def k(self, **kw):
        a = dict(member_id=1, member_is_bot=False, from_id=1, from_is_bot=False, havola_bormi=False,
                 havola_bot_yaratganmi=False, havola_egasi=None, sorov_orqali=False)
        a.update(kw)
        return qoidalar.kim_qoshdi(**a)

    def test_qoshish_usullari(self):
        self.assertEqual(self.k(from_id=2), (2, "qoshdi"))
        self.assertEqual(self.k(), (None, "ozi"))
        self.assertEqual(self.k(havola_bormi=True, havola_bot_yaratganmi=True, havola_egasi=7), (7, "havola"))
        self.assertEqual(self.k(havola_bormi=True, havola_egasi=7), (None, "boshqa-havola"))
        self.assertEqual(self.k(havola_bormi=True, havola_bot_yaratganmi=True, havola_egasi=1), (None, "boshqa-havola"))
        self.assertEqual(self.k(from_id=9, sorov_orqali=True), (None, "sorov"))
        self.assertEqual(self.k(member_is_bot=True, from_id=2), (None, "bot"))
        self.assertEqual(self.k(from_id=2, from_is_bot=True), (None, "ozi"))


class Baza_(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.b = Baza(os.path.join(self.d, "data", "t.db"))

    def test_hisob_va_chiqish(self):
        b = self.b
        b.kirdi(-1, 10, 100, "qoshdi")
        b.kirdi(-1, 11, 100, "havola")
        b.kirdi(-1, 12, 200, "qoshdi")
        b.kirdi(-1, 13, None, "ozi")
        self.assertEqual(b.top(-1), [(100, 2), (200, 1)])
        self.assertEqual(b.chiqdi(-1, 11, "chiqdi"), 100)
        self.assertEqual(b.mening(-1, 100), (1, 1))
        # qayta kirish ikki marta sanalmaydi
        b.kirdi(-1, 10, 100, "qoshdi")
        b.kirdi(-1, 10, 100, "qoshdi")
        self.assertEqual(b.mening(-1, 100), (1, 1))
        s = b.umumiy(-1)
        self.assertEqual((s["turibdi"], s["qoshilgan"], s["ozi"], s["chiqqan"]), (3, 2, 1, 1))

    def test_qayta_kirib_aldash(self):
        b = self.b
        b.kirdi(-1, 10, 100, "qoshdi")
        b.chiqdi(-1, 10, "chiqdi")
        self.assertFalse(b.kirdi(-1, 10, 200, "havola"))  # boshqa havoladan qayta kirdi
        self.assertEqual(b.top(-1), [(100, 1)])            # baribir birinchi qo'shganga
        # botdan oldin kirgan eski a'zo chiqib, havola orqali qaytsa — hech kimga yozilmaydi
        b.chiqdi(-1, 77, "chiqdi")
        b.kirdi(-1, 77, 200, "havola")
        self.assertEqual(b.top(-1), [(100, 1)])

    def test_ozini_ozi(self):
        self.b.kirdi(-1, 5, 5, "qoshdi")
        self.assertEqual(self.b.top(-1), [])

    def test_mavsum(self):
        b = self.b
        b.kirdi(-1, 10, 100, "qoshdi")
        yangi, nusxa = b.yangi_mavsum(os.path.join(self.d, "zaxira"))
        self.assertEqual(yangi, 2)
        self.assertTrue(os.path.getsize(nusxa) > 0)
        self.assertEqual(b.top(-1), [])
        b.chiqdi(-1, 10, "chiqdi")  # eski mavsum odami chiqsa yangi hisob buzilmaydi
        self.assertEqual(b.mening(-1, 100), (0, 0))
        b.kirdi(-1, 20, 100, "havola")
        self.assertEqual(b.top(-1), [(100, 1)])

    def test_kochish(self):
        b = self.b
        b.qoy("guruh_id", -5)
        b.kirdi(-5, 1, 2, "qoshdi")
        b.guruh_kochdi(-5, -1009)
        self.assertEqual(b.guruh(), -1009)
        self.assertEqual(b.top(-1009), [(2, 1)])


if __name__ == "__main__":
    unittest.main()
