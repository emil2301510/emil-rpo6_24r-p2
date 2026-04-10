from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth import login, logout
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.core.paginator import Paginator
from django.db.models import Q, Avg
from django.contrib import messages
from django.http import HttpResponseForbidden

from rest_framework import generics, permissions
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Ad, Category, Favorite, Banner, Review
from .forms import UserRegisterForm, AdForm, ReviewForm
from .serializers import AdSerializer


# ─── АВТОРИЗАЦИЯ ────────────────────────────────────────────────────────────

def register_view(request):
    if request.user.is_authenticated:
        return redirect('ad_list')
    if request.method == 'POST':
        form = UserRegisterForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, 'Аккаунт создан! Теперь вы можете войти.')
            return redirect('login')
    else:
        form = UserRegisterForm()
    return render(request, 'register.html', {'form': form})


def login_view(request):
    if request.user.is_authenticated:
        return redirect('profile')
    if request.method == 'POST':
        form = AuthenticationForm(data=request.POST)
        if form.is_valid():
            login(request, form.get_user())
            return redirect('profile')
    else:
        form = AuthenticationForm()
    return render(request, 'login.html', {'form': form})


def logout_view(request):
    logout(request)
    return redirect('ad_list')


# ─── ПРОФИЛЬ ────────────────────────────────────────────────────────────────

@login_required
def profile_view(request):
    my_ads = Ad.objects.filter(author=request.user).order_by('-created_at')
    favorites = Favorite.objects.filter(user=request.user).select_related('ad')
    reviews = Review.objects.filter(ad_author=request.user).order_by('-created_at')
    avg_rating = reviews.aggregate(avg=Avg('rating'))['avg']
    return render(request, 'profile.html', {
        'my_ads': my_ads,
        'favorites': favorites,
        'reviews': reviews,
        'avg_rating': avg_rating,
    })


# ─── КАТАЛОГ ────────────────────────────────────────────────────────────────

def ad_list_view(request, slug=None):
    # Сначала TOP объявления, потом обычные
    top_ads = Ad.objects.filter(is_moderated=True, is_top=True)
    regular_ads = Ad.objects.filter(is_moderated=True, is_top=False)

    if slug:
        top_ads = top_ads.filter(category__slug=slug)
        regular_ads = regular_ads.filter(category__slug=slug)

    q = request.GET.get('q')
    if q:
        top_ads = top_ads.filter(Q(title__icontains=q) | Q(description__icontains=q))
        regular_ads = regular_ads.filter(Q(title__icontains=q) | Q(description__icontains=q))

    sort = request.GET.get('sort')
    if sort == 'cheap':
        top_ads = top_ads.order_by('price', '-created_at')
        regular_ads = regular_ads.order_by('price', '-created_at')
    elif sort == 'expensive':
        top_ads = top_ads.order_by('-price', '-created_at')
        regular_ads = regular_ads.order_by('-price', '-created_at')
    else:
        top_ads = top_ads.order_by('-created_at')
        regular_ads = regular_ads.order_by('-created_at')

    # Объединяем: TOP сверху
    from itertools import chain
    all_ads = list(chain(top_ads, regular_ads))

    page_obj = Paginator(all_ads, 9).get_page(request.GET.get('page'))

    context = {
        'page_obj': page_obj,
        'categories': Category.objects.all(),
        'banners': Banner.objects.filter(is_active=True),
        'current_category': slug,
        'query_params': request.GET.urlencode(),
    }
    return render(request, 'ad_list.html', context)


def ad_detail_view(request, uuid):
    ad = get_object_or_404(Ad, uuid=uuid)
    is_favorite = request.user.is_authenticated and Favorite.objects.filter(user=request.user, ad=ad).exists()
    reviews = Review.objects.filter(ad_author=ad.author).order_by('-created_at')
    avg_rating = reviews.aggregate(avg=Avg('rating'))['avg']
    already_reviewed = request.user.is_authenticated and Review.objects.filter(reviewer=request.user, ad_author=ad.author).exists()

    review_form = ReviewForm()
    if request.method == 'POST' and request.user.is_authenticated:
        if request.user == ad.author:
            messages.error(request, 'Нельзя оставить отзыв на себя.')
        elif already_reviewed:
            messages.error(request, 'Вы уже оставили отзыв этому автору.')
        else:
            review_form = ReviewForm(request.POST)
            if review_form.is_valid():
                r = review_form.save(commit=False)
                r.reviewer = request.user
                r.ad_author = ad.author
                r.save()
                messages.success(request, 'Отзыв добавлен!')
                return redirect('ad_detail', uuid=uuid)

    return render(request, 'ad_detail.html', {
        'ad': ad,
        'is_favorite': is_favorite,
        'reviews': reviews,
        'avg_rating': avg_rating,
        'review_form': review_form,
        'already_reviewed': already_reviewed,
    })


# ─── CRUD ОБЪЯВЛЕНИЙ ─────────────────────────────────────────────────────────

@login_required
def ad_create_view(request):
    if request.method == 'POST':
        form = AdForm(request.POST, request.FILES)
        if form.is_valid():
            ad = form.save(commit=False)
            ad.author = request.user
            ad.is_moderated = False
            ad.save()
            messages.success(request, 'Объявление отправлено на проверку.')
            return redirect('profile')
    else:
        form = AdForm()
    return render(request, 'ad_form.html', {'form': form})


@login_required
def ad_update_view(request, uuid):
    ad = get_object_or_404(Ad, uuid=uuid)
    if ad.author != request.user:
        return HttpResponseForbidden("Доступ запрещен.")
    if request.method == 'POST':
        form = AdForm(request.POST, request.FILES, instance=ad)
        if form.is_valid():
            form.save()
            messages.success(request, 'Объявление обновлено.')
            return redirect('ad_detail', uuid=ad.uuid)
    else:
        form = AdForm(instance=ad)
    return render(request, 'ad_form.html', {'form': form})


@login_required
def ad_delete_view(request, uuid):
    ad = get_object_or_404(Ad, uuid=uuid)
    if ad.author != request.user:
        return HttpResponseForbidden("Доступ запрещен.")
    if request.method == 'POST':
        ad.delete()
        messages.success(request, 'Объявление удалено.')
        return redirect('profile')
    return render(request, 'ad_confirm_delete.html', {'ad': ad})


# ─── ИЗБРАННОЕ ───────────────────────────────────────────────────────────────

@login_required
def toggle_favorite(request, uuid):
    ad = get_object_or_404(Ad, uuid=uuid)
    fav, created = Favorite.objects.get_or_create(user=request.user, ad=ad)
    if not created:
        fav.delete()
    return redirect(request.META.get('HTTP_REFERER', 'ad_list'))


# ─── REST API ────────────────────────────────────────────────────────────────

class AdListCreateAPIView(generics.ListCreateAPIView):
    serializer_class = AdSerializer
    permission_classes = [permissions.IsAuthenticatedOrReadOnly]

    def get_queryset(self):
        return Ad.objects.filter(is_moderated=True).order_by('-is_top', '-created_at')

    def perform_create(self, serializer):
        serializer.save(author=self.request.user, is_moderated=False)
