# shops/urls.py
from django.urls import path
from . import views

urlpatterns = [
    # Add these to your existing URLs
    path('create/', views.ShopCreateView.as_view(), name='shop-create'),
    path('<int:shop_id>/', views.ShopDetailView.as_view(), name='shop-detail'),
    path('list/', views.ShopListView.as_view(), name='shop-list'),
    path('my-shops/', views.UserShopsView.as_view(), name='user-shops'),

    path('<int:shop_id>/follow/', views.FollowShopView.as_view(), name='shop-follow'),
    path('<int:shop_id>/followers/', views.ShopFollowersView.as_view(), name='shop-followers'),
    path('<int:shop_id>/followers-total/', views.ShopFollowersTotalView.as_view(), name='shop-follow-total'),
    path('followed-shops/', views.UserFollowedShopsView.as_view(), name='followed-shops'),
    path('<int:shop_id>/settings/', views.ShopSettingsView.as_view(), name='shop-settings'),
    path('<int:shop_id>/manage/', views.ShopManagementView.as_view(), name='shop-manage'),
    path('<int:shop_id>/size-charts/', views.SizeChartView.as_view(), name='shop-size-charts'),
    path('size-charts/<int:chart_id>/', views.SizeChartDetailView.as_view(), name='size-chart-detail'),

]
