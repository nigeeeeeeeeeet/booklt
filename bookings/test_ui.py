from django.test import TestCase
from django.urls import reverse


class PageShellTests(TestCase):
    """Каркас сторінки, на який спираються переходи без перезавантаження (PJAX) і нові компоненти."""

    def test_base_layout_has_pjax_anchors_and_mosaic_background(self):
        resp = self.client.get(reverse("room_list"))
        self.assertContains(resp, 'id="main"')
        self.assertContains(resp, 'id="page-scripts"')       # сюди PJAX підміняє скрипти сторінки
        self.assertContains(resp, 'name="csp-nonce"')        # nonce для скриптів нової сторінки
        self.assertContains(resp, 'id="bg-canvas"')          # точкова мозаїка на місці
        self.assertContains(resp, "bg-mosaic.js")
        self.assertNotContains(resp, "bg-aurora")

    def test_room_list_has_liquid_faq(self):
        resp = self.client.get(reverse("room_list"))
        self.assertContains(resp, "data-liquid-accordion")
        self.assertContains(resp, "Часті запитання")
        self.assertContains(resp, "liquid-accordion.js")

    def test_admin_link_is_excluded_from_pjax(self):
        from django.contrib.auth.models import User
        User.objects.create_user("boss", "b@x.com", "pass12345-Long", is_staff=True)
        self.client.login(username="boss", password="pass12345-Long")
        resp = self.client.get(reverse("room_list"))
        self.assertContains(resp, "data-no-pjax")
