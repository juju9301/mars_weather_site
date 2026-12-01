from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import login, authenticate, logout
# from django.contrib.auth.forms import UserCreationForm, AuthenticationForm
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.files.base import ContentFile
from django.core.paginator import Paginator
import requests
from .models import Post, Comment
from weather.models import RemsWeather, Weather
from .forms import RegisterForm, LoginForm, PostForm, CommentForm
from .decorators import redirect_authenticated_user
from django.contrib.auth.models import User
from django.db.models import Count, Max, Min

from .serializers import PostSerializer, CommentSerializer, UserSerializer
from rest_framework import generics, status
from rest_framework.permissions import AllowAny, IsAdminUser, IsAuthenticated
from rest_framework.response import Response


@redirect_authenticated_user
def register(request):
    if request.method == 'POST':
        form = RegisterForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            return redirect('core:index')
    else:
        form = RegisterForm()
    return render(request, 'core/register.html', {'form': form})

@redirect_authenticated_user
def login_view(request):
    if request.method == 'POST':
        form = LoginForm(request, data=request.POST)
        if form.is_valid():
            user = form.get_user()
            login(request, user)
            return redirect('core:index')
    else:
        form = LoginForm()
    return render(request, 'core/login.html', {'form': form})

def logout_view(request):
    if request.method == 'POST':
        logout(request)
        return redirect('core:index')

def index(request):
    inta_weather = Weather.objects.filter(source='inta-csic')
    rems_weather = RemsWeather.objects.all()
    inta_recent_sol = inta_weather.order_by('-sol').first()
    rems_recent_sol = rems_weather.order_by('-sol').first()
    if rems_recent_sol and (
        inta_recent_sol is None or rems_recent_sol.sol > inta_recent_sol.sol
    ):
        recent_sol = rems_recent_sol
        recent_sol_source = 'REMS'
    else:
        recent_sol = inta_recent_sol
        recent_sol_source = 'INTA' if inta_recent_sol else None

    champions = []
    source_weather = (
        ('INTA', inta_weather),
        ('REMS', rems_weather),
    )
    champion_fields = (
        ('Warmest air', 'max_temp', True, '°C'),
        ('Coldest air', 'min_temp', False, '°C'),
        ('Warmest ground', 'max_gts_temp', True, '°C'),
        ('Coldest ground', 'min_gts_temp', False, '°C'),
        ('Highest pressure', 'pressure', True, 'Pa'),
        ('Lowest pressure', 'pressure', False, 'Pa'),
    )
    for label, field, highest_first, unit in champion_fields:
        ordering = f'-{field}' if highest_first else field
        source_champions = {}
        for source_name, queryset in source_weather:
            record = (
                queryset.filter(**{f'{field}__isnull': False})
                .only('sol', 'terrestrial_date', field)
                .order_by(ordering, 'sol')
                .first()
            )
            source_champions[source_name] = {
                'record': record,
                'value': getattr(record, field) if record is not None else None,
            }
        champions.append({
            'label': label,
            'unit': unit,
            'sources': source_champions,
        })

    coverage = {}
    for source_name, queryset in source_weather:
        summary = queryset.aggregate(
            record_count=Count('id'),
            min_sol=Min('sol'),
            max_sol=Max('sol'),
        )
        if summary['record_count']:
            sol_span = summary['max_sol'] - summary['min_sol'] + 1
            coverage[source_name] = {
                **summary,
                'sol_span': sol_span,
                'missing_count': sol_span - summary['record_count'],
                'percentage': round(summary['record_count'] / sol_span * 100, 1),
            }
        else:
            coverage[source_name] = {
                **summary,
                'sol_span': 0,
                'missing_count': 0,
                'percentage': 0,
            }
    if not any(source['record_count'] for source in coverage.values()):
        coverage = None

    return render(request, 'index.html', {
        'recent_sol': recent_sol,
        'recent_sol_source': recent_sol_source,
        'champions': champions,
        'coverage': coverage,
    })

def community_posts(request):
    posts_list = Post.objects.all().order_by('-created_at')
    paginator = Paginator(posts_list, 5)  # Show 5 posts per page

    page_number = request.GET.get('page')
    posts = paginator.get_page(page_number)
    return render(request, 'core/community_posts.html', {'posts': posts})

@login_required
def add_post(request):
    if not request.user.is_staff:
        raise PermissionDenied

    if request.method == 'POST':
        form = PostForm(request.POST, request.FILES)
        if form.is_valid():
            post = form.save(commit=False)
            post.author = request.user
            random_mars_image_url = form.cleaned_data.get('random_mars_image_url')
            if random_mars_image_url:
                response = requests.get(random_mars_image_url)
                if response.status_code == 200:
                    post.image.save(f"random_mars_image_{post.id}.jpg", ContentFile(response.content), save=False)
            post.save()
            return redirect('core:community_posts')
    else:
        form = PostForm()
    return render(request, 'core/add_post.html', {'form': form})

@login_required
def add_comment(request, post_id):
    post = get_object_or_404(Post, id=post_id)
    if request.method == 'POST':
        form = CommentForm(request.POST)
        if form.is_valid():
            comment = form.save(commit=False)
            comment.post = post
            comment.author = request.user
            comment.save()
            return redirect('core:community_posts')
    else:
        form = CommentForm()
    return render(request, 'core/add_comment.html', {'form': form, 'post': post, 'comments': post.comments.all()})

# test endpoint views

class PostListCreateApiView(generics.ListCreateAPIView):
    queryset = Post.objects.all()
    serializer_class = PostSerializer

    def get_permissions(self):
        if self.request.method == 'POST':
            return [IsAdminUser()]
        return [AllowAny()]

    def create(self, request, *args, **kwargs):
        if isinstance(request.data, list):
            serializer = self.get_serializer(data=request.data, many=True)
        else:
            serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        self.perform_create(serializer)
        headers =  self.get_success_headers(serializer.data)
        return Response(serializer.data, status=status.HTTP_201_CREATED, headers=headers)

    def perform_create(self, serializer):
        serializer.save(author=self.request.user)

class PostDeleteApiView(generics.DestroyAPIView):
    queryset = Post.objects.all()
    serializer_class = PostSerializer
    permission_classes = [IsAdminUser]

    def delete(self, request, *args, **kwargs):
        ids = request.data.get('ids', None)
        if ids:
            posts = Post.objects.filter(id__in=ids)
        else:
            posts = Post.objects.all()
        count = posts.count()
        posts.delete()
        return Response({'deleted': count}, status=status.HTTP_204_NO_CONTENT)

class CommentListCreateApiView(generics.ListCreateAPIView):
    queryset = Comment.objects.all()
    serializer_class = CommentSerializer

    def get_permissions(self):
        if self.request.method == 'POST':
            return [IsAuthenticated()]
        return [AllowAny()]

    def get_queryset(self):
        post_id = self.request.query_params.get('post_id')
        if post_id:
            return Comment.objects.filter(post_id=post_id)
        return super().get_queryset()

    def create(self, request, *args, **kwargs):
        if isinstance(request.data, list):
            serializer = self.get_serializer(data=request.data, many=True)
        else:
            serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        self.perform_create(serializer)
        headers =  self.get_success_headers(serializer.data)
        return Response(serializer.data, status=status.HTTP_201_CREATED, headers=headers)

    def perform_create(self, serializer):
        serializer.save(author=self.request.user)
        
class CommentDeleteApiView(generics.DestroyAPIView):
    queryset = Comment.objects.all()
    serializer_class = CommentSerializer
    permission_classes = [IsAdminUser]

    def delete(self, request, *args, **kwargs):
        ids = request.data.get('ids', [])
        if not ids:
            return Response({'error': 'No IDs provided'}, status=status.HTTP_400_BAD_REQUEST)
        comments = Comment.objects.filter(id__in=ids)
        count = comments.count()
        comments.delete()
        return Response({'deleted': count}, status=status.HTTP_204_NO_CONTENT)
    
class UserDeleteApiView(generics.DestroyAPIView):
    permission_classes = [IsAdminUser]

    def delete(self, request, *args, **kwargs):
        ids = request.data.get('ids', None)
        if ids:
            users = User.objects.filter(id__in=ids)
        else:
            users = User.objects.all()
        ids = list(users.values_list('id', flat=True))
        users.delete()
        return Response({'deleted': ids}, status=status.HTTP_204_NO_CONTENT)
    
class UserListApiView(generics.ListAPIView):
    queryset = User.objects.all()
    serializer_class = UserSerializer

