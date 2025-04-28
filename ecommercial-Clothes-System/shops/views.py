# shops/views.py
import cloudinary.uploader
from rest_framework.parsers import MultiPartParser, FormParser

from core.permission import IsShopOwner, IsCustomer
from .serializers import ShopCreateSerializer
from django.shortcuts import get_object_or_404
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status, permissions
from .models import Shop
from .serializers import ShopDetailSerializer, ShopListSerializer
from .models import ShopFollower
from .serializers import ShopFollowerSerializer, ShopSettingSerializer
from .models import ShopSetting
from .serializers import ShopSettingUpdateSerializer, ShopUpdateSerializer


class ShopCreateView(APIView):
    # Lớp quyền - Chỉ cho phép chủ cửa hàng truy cập
    permission_classes = [IsShopOwner]
    parser_classes = (MultiPartParser, FormParser)

    def post(self, request):
        # Xử lý tải lên logo vào Cloudinary
        if 'logo' in request.FILES:
            logo_file = request.FILES['logo']
            upload_result = cloudinary.uploader.upload(
                logo_file,
                folder=f"shops/{request.user.id}/logos",
            )
            logo_url = upload_result.get('secure_url')
            request.data['logo'] = logo_url  # Gán lại vào data

        # Xử lý tải lên banner vào Cloudinary
        if 'banner' in request.FILES:
            banner_file = request.FILES['banner']
            upload_result = cloudinary.uploader.upload(
                banner_file,
                folder=f"shops/{request.user.id}/banners",
            )
            banner_url = upload_result.get('secure_url')
            request.data['banner'] = banner_url  # Gán lại vào data

        serializer = ShopCreateSerializer(data=request.data, context={'request': request})

        if serializer.is_valid():
            shop = serializer.save()

            return Response({
                'status': 'success',
                'message': 'Đã tạo cửa hàng thành công',
                'data': {
                    'id': shop.id,
                    'name': shop.name,
                    'status': shop.status,
                    'logo_url': shop.logo,
                    'banner_url': shop.banner,
                    'owner_id': shop.owner.id
                }
            }, status=status.HTTP_201_CREATED)

        return Response({
            'status': 'error',
            'message': 'Không thể tạo cửa hàng',
            'errors': serializer.errors
        }, status=status.HTTP_400_BAD_REQUEST)


class ShopDetailView(APIView):
    # Lớp quyền - Cho phép tất cả người dùng truy cập
    permission_classes = [permissions.AllowAny]
    
    def get(self, request, shop_id):
        # Lấy thông tin chi tiết cửa hàng
        shop = get_object_or_404(Shop, id=shop_id)
        serializer = ShopDetailSerializer(shop)
        return Response({
            'status': 'success',
            'message': 'Đã lấy thông tin chi tiết cửa hàng',
            'data': serializer.data
        }, status=status.HTTP_200_OK)


class ShopListView(APIView):
    # Lớp quyền - Cho phép tất cả người dùng truy cập
    permission_classes = [permissions.AllowAny]
    
    def get(self, request):
        # Lấy tham số truy vấn để lọc
        status_filter = request.query_params.get('status')
        owner_id = request.query_params.get('owner_id')
        search_query = request.query_params.get('search')
        
        # Bắt đầu với tất cả cửa hàng
        shops = Shop.objects.select_related('owner').all()
        
        # Áp dụng bộ lọc nếu được cung cấp
        if status_filter:
            shops = shops.filter(status=status_filter)
        
        if owner_id:
            shops = shops.filter(owner_id=owner_id)
        
        if search_query:
            shops = shops.filter(name__icontains=search_query)
        
        # Lấy tham số phân trang
        page = int(request.query_params.get('page', 1))
        page_size = int(request.query_params.get('page_size', 10))
        
        # Phân trang thủ công (có thể sử dụng lớp phân trang DRF thay thế)
        start = (page - 1) * page_size
        end = start + page_size
        
        # Lấy tổng số để hiển thị thông tin phân trang
        total_count = shops.count()
        shops = shops[start:end]
        
        serializer = ShopListSerializer(shops, many=True)
        
        return Response({
            'status': 'success',
            'message': 'Đã lấy danh sách cửa hàng thành công',
            'data': {
                'shops': serializer.data,
                'pagination': {
                    'total': total_count,
                    'page': page,
                    'page_size': page_size,
                    'total_pages': (total_count + page_size - 1) // page_size
                }
            }
        }, status=status.HTTP_200_OK)


class UserShopsView(APIView):
    # Lớp quyền - Yêu cầu người dùng đã xác thực
    permission_classes = [permissions.IsAuthenticated]
    
    def get(self, request):
        """Lấy danh sách cửa hàng thuộc sở hữu của người dùng đã xác thực"""
        user = request.user
        shops = Shop.objects.filter(owner=user)
        if not shops.exists():
            return Response({
                'status': 'error',
                'message': 'Bạn chưa sở hữu của hàng nào.',
                'data': []
            }, status=status.HTTP_404_NOT_FOUND)
        serializer = ShopListSerializer(shops, many=True)
        
        return Response({
            'status': 'success',
            'message': 'Đã lấy danh sách cửa hàng của bạn thành công',
            'data': serializer.data
        }, status=status.HTTP_200_OK)


class FollowShopView(APIView):
    # Lớp quyền - Yêu cầu người dùng đã xác thực và là customer
    permission_classes = [IsCustomer]
    
    def post(self, request, shop_id):
        """Theo dõi một cửa hàng"""
        user = request.user
        shop = get_object_or_404(Shop, id=shop_id)
        
        # Kiểm tra xem người dùng có phải là customer không
        if user.role != 'customer':
            return Response({
                'status': 'error',
                'message': 'Chỉ khách hàng mới có thể theo dõi cửa hàng'
            }, status=status.HTTP_403_FORBIDDEN)
        
        # Ngăn chủ cửa hàng theo dõi cửa hàng của chính họ
        if shop.owner == user:
            return Response({
                'status': 'error',
                'message': 'Bạn không thể theo dõi cửa hàng của chính mình'
            }, status=status.HTTP_400_BAD_REQUEST)
        
        # Kiểm tra nếu đã theo dõi
        if ShopFollower.objects.filter(user=user, shop=shop).exists():
            return Response({
                'status': 'error',
                'message': 'Bạn đã theo dõi cửa hàng này rồi'
            }, status=status.HTTP_400_BAD_REQUEST)
        
        # Tạo mối quan hệ người theo dõi
        follower = ShopFollower.objects.create(user=user, shop=shop)
        
        return Response({
            'status': 'success',
            'message': f'Bạn đã bắt đầu theo dõi {shop.name}',
            'data': ShopFollowerSerializer(follower).data
        }, status=status.HTTP_201_CREATED)
    
    def delete(self, request, shop_id):
        """Hủy theo dõi một cửa hàng"""
        user = request.user
        shop = get_object_or_404(Shop, id=shop_id)
        
        # Tìm và xóa mối quan hệ người theo dõi
        follower = ShopFollower.objects.filter(user=user, shop=shop).first()
        
        if not follower:
            return Response({
                'status': 'error',
                'message': 'Bạn chưa theo dõi cửa hàng này'
            }, status=status.HTTP_400_BAD_REQUEST)
        
        follower.delete()
        
        return Response({
            'status': 'success',
            'message': f'Bạn đã ngừng theo dõi {shop.name}'
        }, status=status.HTTP_200_OK)


class ShopFollowersView(APIView):
    # Lớp quyền - Yêu cầu người dùng đã xác thực
    permission_classes = [permissions.IsAuthenticated]
    
    def get(self, request, shop_id):
        """Lấy tất cả người theo dõi của một cửa hàng"""
        shop = get_object_or_404(Shop, id=shop_id)
        
        # Kiểm tra xem người dùng có phải là chủ cửa hàng
        if shop.owner != request.user:
            return Response({
                'status': 'error',
                'message': 'Chỉ chủ cửa hàng mới có thể xem danh sách người theo dõi'
            }, status=status.HTTP_403_FORBIDDEN)
        
        followers = ShopFollower.objects.filter(shop=shop).select_related('user')
        
        # Kiểm tra nếu không có người theo dõi
        if not followers.exists():
            return Response({
                'status': 'success',
                'message': 'Cửa hàng chưa có người theo dõi nào',
                'data': {
                    'total_followers': 0,
                    'followers': []
                }
            }, status=status.HTTP_200_OK)
        
        serializer = ShopFollowerSerializer(followers, many=True)
        
        return Response({
            'status': 'success',
            'message': 'Đã lấy danh sách người theo dõi cửa hàng',
            'data': {
                'total_followers': followers.count(),
                'followers': serializer.data
            }
        }, status=status.HTTP_200_OK)


class ShopFollowersTotalView(APIView):
    # Lớp quyền - Yêu cầu người dùng đã xác thực
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, shop_id):
        """Lấy tất cả người theo dõi của một cửa hàng"""
        shop = get_object_or_404(Shop, id=shop_id)

        # Kiểm tra xem người dùng có phải là chủ cửa hàng
        if shop.owner != request.user:
            return Response({
                'status': 'error',
                'message': 'Chỉ chủ cửa hàng mới có thể xem danh sách người theo dõi'
            }, status=status.HTTP_403_FORBIDDEN)

        followers = ShopFollower.objects.filter(shop=shop).select_related('user')

        # Kiểm tra nếu không có người theo dõi
        if not followers.exists():
            return Response({
                'status': 'success',
                'message': 'Cửa hàng chưa có người theo dõi nào',
                'data': {
                    'total_followers': 0,
                }
            }, status=status.HTTP_200_OK)

        serializer = ShopFollowerSerializer(followers, many=True)

        return Response({
            'status': 'success',
            'message': 'Đã lấy danh sách người theo dõi cửa hàng',
            'data': {
                'total_followers': followers.count(),
            }
        }, status=status.HTTP_200_OK)

class UserFollowedShopsView(APIView):
    # Lớp quyền - Chỉ cho phép khách hàng truy cập
    permission_classes = [IsCustomer]
    
    def get(self, request):
        """Lấy tất cả cửa hàng mà người dùng hiện tại đang theo dõi"""
        user = request.user
        
        # Kiểm tra xem người dùng có vai trò 'customer' không
        if user.role != 'customer':
            return Response({
                'status': 'error',
                'message': 'Chức năng này chỉ dành cho khách hàng'
            }, status=status.HTTP_403_FORBIDDEN)
        
        followed_shops = ShopFollower.objects.filter(user=user).select_related('shop')
        
        if not followed_shops.exists():
            return Response({
                'status': 'error',
                'message': 'Bạn chưa theo dõi cửa hàng nào',
                'data': []
            }, status=status.HTTP_404_NOT_FOUND)
        
        shops = [follow.shop for follow in followed_shops]
        serializer = ShopListSerializer(shops, many=True)
        
        return Response({
            'status': 'success',
            'message': 'Đã lấy danh sách cửa hàng đang theo dõi',
            'data': serializer.data
        }, status=status.HTTP_200_OK)


class ShopSettingsView(APIView):
    # Lớp quyền - Yêu cầu người dùng đã xác thực
    permission_classes = [permissions.IsAuthenticated]
    
    def get(self, request, shop_id):
        """Lấy cài đặt cửa hàng"""
        shop = get_object_or_404(Shop, id=shop_id)
        
        # Đảm bảo người dùng là chủ cửa hàng
        if shop.owner != request.user:
            return Response({
                'status': 'error',
                'message': 'Chỉ chủ cửa hàng mới có thể truy cập cài đặt cửa hàng'
            }, status=status.HTTP_403_FORBIDDEN)
        
        settings = get_object_or_404(ShopSetting, shop=shop)
        serializer = ShopSettingSerializer(settings)
        
        return Response({
            'status': 'success',
            'message': 'Đã lấy cài đặt cửa hàng',
            'data': serializer.data
        }, status=status.HTTP_200_OK)
    
    def put(self, request, shop_id):
        """Cập nhật cài đặt cửa hàng"""
        shop = get_object_or_404(Shop, id=shop_id)
        
        # Đảm bảo người dùng là chủ cửa hàng
        if shop.owner != request.user:
            return Response({
                'status': 'error',
                'message': 'Chỉ chủ cửa hàng mới có thể cập nhật cài đặt cửa hàng'
            }, status=status.HTTP_403_FORBIDDEN)
        
        settings = get_object_or_404(ShopSetting, shop=shop)
        serializer = ShopSettingUpdateSerializer(settings, data=request.data)
        
        if serializer.is_valid():
            serializer.save()
            return Response({
                'status': 'success',
                'message': 'Đã cập nhật cài đặt cửa hàng thành công',
                'data': serializer.data
            }, status=status.HTTP_200_OK)
        
        return Response({
            'status': 'error',
            'message': 'Không thể cập nhật cài đặt cửa hàng',
            'errors': serializer.errors
        }, status=status.HTTP_400_BAD_REQUEST)


class ShopManagementView(APIView):
    # Lớp quyền - Yêu cầu người dùng đã xác thực
    permission_classes = [permissions.IsAuthenticated]
    parser_classes = (MultiPartParser, FormParser)

    def get(self, request, shop_id):
        """Lấy thông tin chi tiết cửa hàng để chỉnh sửa"""
        shop = get_object_or_404(Shop, id=shop_id)

        # Đảm bảo người dùng là chủ cửa hàng
        if shop.owner != request.user:
            return Response({
                'status': 'error',
                'message': 'Chỉ chủ cửa hàng mới có thể truy cập quản lý cửa hàng'
            }, status=status.HTTP_403_FORBIDDEN)

        serializer = ShopDetailSerializer(shop)

        return Response({
            'status': 'success',
            'message': 'Đã lấy thông tin chi tiết cửa hàng',
            'data': serializer.data
        }, status=status.HTTP_200_OK)

    def put(self, request, shop_id):
        """Cập nhật thông tin chi tiết cửa hàng"""
        shop = get_object_or_404(Shop, id=shop_id)

        # Đảm bảo người dùng là chủ cửa hàng
        if shop.owner != request.user:
            return Response({
                'status': 'error',
                'message': 'Chỉ chủ cửa hàng mới có thể cập nhật thông tin cửa hàng'
            }, status=status.HTTP_403_FORBIDDEN)

        serializer = ShopUpdateSerializer(shop, data=request.data)

        if serializer.is_valid():
            # Xử lý cập nhật logo
            if 'logo' in request.FILES:
                logo_file = request.FILES['logo']
                upload_result = cloudinary.uploader.upload(
                    logo_file,
                    folder=f"shops/{shop.owner.id}/logos",
                )
                shop.logo = upload_result.get('secure_url')

            # Xử lý cập nhật banner
            if 'banner' in request.FILES:
                banner_file = request.FILES['banner']
                upload_result = cloudinary.uploader.upload(
                    banner_file,
                    folder=f"shops/{shop.owner.id}/banners",
                )
                shop.banner = upload_result.get('secure_url')

            # Lưu dữ liệu đã xác thực
            shop = serializer.save()

            return Response({
                'status': 'success',
                'message': 'Đã cập nhật cửa hàng thành công',
                'data': ShopDetailSerializer(shop).data
            }, status=status.HTTP_200_OK)

        return Response({
            'status': 'error',
            'message': 'Không thể cập nhật cửa hàng',
            'errors': serializer.errors
        }, status=status.HTTP_400_BAD_REQUEST)

    def delete(self, request, shop_id):
        """Xóa cửa hàng"""
        shop = get_object_or_404(Shop, id=shop_id)

        # Đảm bảo người dùng là chủ cửa hàng
        if shop.owner != request.user:
            return Response({
                'status': 'error',
                'message': 'Chỉ chủ cửa hàng mới có thể xóa cửa hàng'
            }, status=status.HTTP_403_FORBIDDEN)

        # Kiểm tra xem cửa hàng có sản phẩm hay không
        # Bạn có thể tùy chỉnh điều này dựa trên logic kinh doanh của bạn
        if shop.products.exists():
            return Response({
                'status': 'error',
                'message': 'Không thể xóa cửa hàng có sản phẩm. Vui lòng xóa tất cả sản phẩm trước.'
            }, status=status.HTTP_400_BAD_REQUEST)

        # Lưu tên cửa hàng để trả về trong phản hồi
        shop_name = shop.name

        # Xóa cửa hàng
        shop.delete()

        return Response({
            'status': 'success',
            'message': f'Cửa hàng "{shop_name}" đã được xóa thành công'
        }, status=status.HTTP_200_OK)

# Thêm các view này

from .models import SizeChart
from .serializers import SizeChartSerializer

class SizeChartView(APIView):
    # Lớp quyền - Yêu cầu người dùng đã xác thực
    permission_classes = [permissions.IsAuthenticated]
    
    def get(self, request, shop_id):
        """Lấy tất cả biểu đồ kích thước cho một cửa hàng"""
        shop = get_object_or_404(Shop, id=shop_id)
        
        # Xác định xem người dùng có phải là chủ sở hữu (để có quyền chỉnh sửa)
        is_owner = shop.owner == request.user
        
        size_charts = SizeChart.objects.filter(shop=shop)
        serializer = SizeChartSerializer(size_charts, many=True)
        
        return Response({
            'status': 'success',
            'message': 'Đã lấy bảng kích thước',
            'data': {
                'size_charts': serializer.data,
                'is_owner': is_owner
            }
        }, status=status.HTTP_200_OK)
    
    def post(self, request, shop_id):
        """Tạo biểu đồ kích thước mới"""
        shop = get_object_or_404(Shop, id=shop_id)
        
        # Đảm bảo người dùng là chủ cửa hàng
        if shop.owner != request.user:
            return Response({
                'status': 'error',
                'message': 'Chỉ chủ cửa hàng mới có thể tạo bảng kích thước'
            }, status=status.HTTP_403_FORBIDDEN)
        
        serializer = SizeChartSerializer(data=request.data)
        
        if serializer.is_valid():
            serializer.save(shop=shop)
            
            return Response({
                'status': 'success',
                'message': 'Đã tạo bảng kích thước thành công',
                'data': serializer.data
            }, status=status.HTTP_201_CREATED)
        
        return Response({
            'status': 'error',
            'message': 'Không thể tạo bảng kích thước',
            'errors': serializer.errors
        }, status=status.HTTP_400_BAD_REQUEST)


class SizeChartDetailView(APIView):
    # Lớp quyền - Yêu cầu người dùng đã xác thực
    permission_classes = [permissions.IsAuthenticated]
    
    def get(self, request, chart_id):
        """Lấy một biểu đồ kích thước cụ thể"""
        size_chart = get_object_or_404(SizeChart, id=chart_id)
        
        # Bất kỳ ai cũng có thể xem biểu đồ kích thước
        serializer = SizeChartSerializer(size_chart)
        
        return Response({
            'status': 'success',
            'message': 'Đã lấy bảng kích thước',
            'data': serializer.data
        }, status=status.HTTP_200_OK)
    
    def put(self, request, chart_id):
        """Cập nhật biểu đồ kích thước"""
        size_chart = get_object_or_404(SizeChart, id=chart_id)
        
        # Đảm bảo người dùng là chủ cửa hàng
        if size_chart.shop.owner != request.user:
            return Response({
                'status': 'error',
                'message': 'Chỉ chủ cửa hàng mới có thể cập nhật bảng kích thước'
            }, status=status.HTTP_403_FORBIDDEN)
        
        serializer = SizeChartSerializer(size_chart, data=request.data)
        
        if serializer.is_valid():
            serializer.save()
            
            return Response({
                'status': 'success',
                'message': 'Đã cập nhật bảng kích thước thành công',
                'data': serializer.data
            }, status=status.HTTP_200_OK)
        
        return Response({
            'status': 'error',
            'message': 'Không thể cập nhật bảng kích thước',
            'errors': serializer.errors
        }, status=status.HTTP_400_BAD_REQUEST)
    
    def delete(self, request, chart_id):
        """Xóa một biểu đồ kích thước"""
        size_chart = get_object_or_404(SizeChart, id=chart_id)
        
        # Đảm bảo người dùng là chủ cửa hàng
        if size_chart.shop.owner != request.user:
            return Response({
                'status': 'error',
                'message': 'Chỉ chủ cửa hàng mới có thể xóa bảng kích thước'
            }, status=status.HTTP_403_FORBIDDEN)
        
        # Lưu tên biểu đồ để trả về trong phản hồi
        chart_name = size_chart.name
        
        # Xóa biểu đồ
        size_chart.delete()
        
        return Response({
            'status': 'success',
            'message': f'Bảng kích thước "{chart_name}" đã được xóa thành công'
        }, status=status.HTTP_200_OK)