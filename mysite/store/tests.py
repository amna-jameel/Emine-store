from django.test import TestCase
from django.urls import reverse


class StoreTests(TestCase):
    def test_home_page_loads(self):
        response = self.client.get(reverse('home'))
        self.assertEqual(response.status_code, 200)

    def test_cart_add_updates_session(self):
        response = self.client.post(
            reverse('cart_add', args=['gentle-face-cleanser']),
            {'quantity': 2},
        )
        self.assertRedirects(response, reverse('cart'), fetch_redirect_response=False)
        self.assertEqual(
            self.client.session['cart']['gentle-face-cleanser'],
            2,
        )

    def test_checkout_requires_items(self):
        response = self.client.get(reverse('checkout'))
        self.assertRedirects(response, reverse('shop'), fetch_redirect_response=False)
