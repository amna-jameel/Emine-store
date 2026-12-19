from django.contrib import messages
from django.db import transaction
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from store.catalog import CATALOG, SHIPPING_FEE
from store.forms import CheckoutForm
from store.models import Order, OrderItem

MAX_QTY = 10


def _products():
    return [dict(slug=s, **p) for s, p in CATALOG.items()]


def _get_cart(request):
    cart = request.session.get('cart')
    return cart if isinstance(cart, dict) else {}


def _cart_context(request):
    items, subtotal = [], 0
    for slug, qty in _get_cart(request).items():
        product = CATALOG.get(slug)
        if not product:
            continue
        line = product['price'] * qty
        subtotal += line
        items.append({'slug': slug, 'quantity': qty, 'line_total': line, **product})
    shipping = SHIPPING_FEE if items else 0
    return {
        'items': items,
        'item_count': sum(i['quantity'] for i in items),
        'subtotal': subtotal,
        'shipping': shipping,
        'total': subtotal + shipping,
    }


def _clamp(value):
    try:
        return max(0, min(int(value), MAX_QTY))
    except (TypeError, ValueError):
        return 1


def home(request):
    featured = [dict(slug=s, **CATALOG[s]) for s in
                ('gentle-face-cleanser', 'vitamin-c-serum', 'daily-moisturizer', 'sun-protection-spf-50')]
    return render(request, 'store/index.html', {'featured': featured, 'featured_serum': dict(slug='vitamin-c-serum', **CATALOG['vitamin-c-serum'])})


def shop(request):
    return render(request, 'store/shop.html', {'products': _products()})


def product_detail(request, slug):
    product = CATALOG.get(slug)
    if product is None:
        raise Http404('Product not found')
    related = [dict(slug=s, **p) for s, p in CATALOG.items()
               if p['category'] == product['category'] and s != slug]
    return render(request, 'store/product.html', {
        'product': dict(slug=slug, **product), 'related': related, 'max_qty': MAX_QTY,
    })


def cart(request):
    return render(request, 'store/cart.html', {**_cart_context(request), 'max_qty': MAX_QTY})


@require_POST
def cart_add(request, slug):
    if slug not in CATALOG:
        raise Http404('Product not found')
    qty = _clamp(request.POST.get('quantity', 1)) or 1
    bag = _get_cart(request)
    bag[slug] = min(bag.get(slug, 0) + qty, MAX_QTY)
    request.session['cart'] = bag
    messages.success(request, f"{CATALOG[slug]['name']} added to your bag.")
    if request.POST.get('buy_now'):
        return redirect('checkout')
    return redirect('cart')


@require_POST
def cart_update(request, slug):
    bag = _get_cart(request)
    if slug in bag:
        qty = _clamp(request.POST.get('quantity', 1))
        if qty == 0:
            del bag[slug]
        else:
            bag[slug] = qty
        request.session['cart'] = bag
    return redirect('cart')


@require_POST
def cart_remove(request, slug):
    bag = _get_cart(request)
    if bag.pop(slug, None) is not None:
        request.session['cart'] = bag
        messages.info(request, 'Item removed from your bag.')
    return redirect('cart')


def checkout(request):
    ctx = _cart_context(request)
    if not ctx['items']:
        messages.info(request, 'Your bag is empty. Add a product to checkout.')
        return redirect('shop')

    if request.method == 'POST':
        form = CheckoutForm(request.POST)
        if form.is_valid():
            with transaction.atomic():
                order = form.save(commit=False)
                order.payment_method = Order.PAYMENT_COD
                order.subtotal, order.shipping, order.total = ctx['subtotal'], ctx['shipping'], ctx['total']
                order.save()
                OrderItem.objects.bulk_create([
                    OrderItem(order=order, product_slug=i['slug'], product_name=i['name'],
                              category=i['category'], image=i['image'],
                              unit_price=i['price'], quantity=i['quantity'])
                    for i in ctx['items']
                ])
            request.session['cart'] = {}
            request.session['last_order_id'] = order.pk
            return redirect('order_confirmation', order_id=order.pk)
    else:
        form = CheckoutForm()

    return render(request, 'store/checkout.html', {**ctx, 'form': form})


def order_confirmation(request, order_id):
    # Only the browser session that placed the order may view it.
    if request.session.get('last_order_id') != order_id:
        raise Http404('Order not found')
    order = get_object_or_404(Order.objects.prefetch_related('items'), pk=order_id)
    return render(request, 'store/order_confirmation.html', {'order': order})
