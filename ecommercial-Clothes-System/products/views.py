import logging

import cloudinary.uploader
from django.utils.text import slugify
from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status, permissions
from rest_framework.parsers import MultiPartParser, FormParser
from core.permission import IsShopOwner
from shops.models import Shop
from .models import (
    Product, ProductImage, ProductVariant,
    Attribute, AttributeValue, VariantAttributeValue,
    Tag, ProductTag, Category, Brand
)
from .serializers import (
    ProductSerializer, ProductDetailSerializer, ProductCreateSerializer,
    ProductVariantSerializer, ProductImageSerializer, CategoryListSerializer, CategoryTreeSerializer
)


class ShopProductsView(APIView):
    """API để quản lý sản phẩm cho chủ cửa hàng"""
    permission_classes = [IsShopOwner]
    parser_classes = (MultiPartParser, FormParser)

    def get(self, request, shop_id):
        """Lấy danh sách sản phẩm thuộc cửa hàng"""
        shop = get_object_or_404(Shop, id=shop_id)

        # Kiểm tra quyền sở hữu cửa hàng
        if shop.owner != request.user:
            return Response({
                'status': 'error',
                'message': 'Bạn không có quyền truy cập sản phẩm của cửa hàng này'
            }, status=status.HTTP_403_FORBIDDEN)

        # Lấy tham số truy vấn để lọc
        product_status = request.query_params.get('status')
        category_id = request.query_params.get('category_id')
        search_query = request.query_params.get('search')
        sort_by = request.query_params.get('sort_by', 'created_at')
        sort_order = request.query_params.get('sort_order', 'desc')

        # Bắt đầu với tất cả sản phẩm của cửa hàng
        products = Product.objects.filter(shop=shop)

        # Áp dụng bộ lọc nếu được cung cấp
        if product_status:
            products = products.filter(status=product_status)

        if category_id:
            products = products.filter(category_id=category_id)

        if search_query:
            products = products.filter(name__icontains=search_query)

        # Sắp xếp
        order_prefix = '-' if sort_order.lower() == 'desc' else ''
        if sort_by in ['name', 'price', 'stock', 'created_at', 'updated_at', 'sold_count', 'view_count']:
            products = products.order_by(f"{order_prefix}{sort_by}")

        # Phân trang
        page = int(request.query_params.get('page', 1))
        page_size = int(request.query_params.get('page_size', 10))
        total_count = products.count()

        start = (page - 1) * page_size
        end = start + page_size
        products = products[start:end]

        serializer = ProductSerializer(products, many=True)

        return Response({
            'status': 'success',
            'message': 'Đã lấy danh sách sản phẩm thành công',
            'data': {
                'products': serializer.data,
                'pagination': {
                    'total': total_count,
                    'page': page,
                    'page_size': page_size,
                    'total_pages': (total_count + page_size - 1) // page_size
                }
            }
        }, status=status.HTTP_200_OK)

    @transaction.atomic
    def post(self, request, shop_id):
        """Tạo sản phẩm mới cho cửa hàng"""
        shop = get_object_or_404(Shop, id=shop_id)
        # logging.log(request.data)
        # Kiểm tra quyền sở hữu cửa hàng
        if shop.owner != request.user:
            return Response({
                'status': 'error',
                'message': 'Bạn không có quyền tạo sản phẩm cho cửa hàng này'
            }, status=status.HTTP_403_FORBIDDEN)

        # Thêm thông tin shop vào dữ liệu
        data = request.data.copy()
        data['shop'] = shop_id

        # Tạo slug từ tên sản phẩm nếu không được cung cấp
        if 'slug' not in data or not data['slug']:
            data['slug'] = slugify(data.get('name', '')) + '-' + str(shop.id)

        # Xử lý hình ảnh
        images_data = []
        if 'images' in request.FILES:
            images = request.FILES.getlist('images')
            for index, image_file in enumerate(images):
                upload_result = cloudinary.uploader.upload(
                    image_file,
                    folder=f"shops/{shop.id}/products",
                )
                image_url = upload_result.get('secure_url')
                images_data.append({
                    'image_url': image_url,
                    'is_thumbnail': index == 0,  # Đặt ảnh đầu tiên làm ảnh đại diện
                    'display_order': index
                })

        # Xử lý thuộc tính và biến thể
        attributes_data = data.pop('attributes', [])
        variants_data = data.pop('variants', [])

        # Serializer cho sản phẩm
        serializer = ProductCreateSerializer(data=data)

        if serializer.is_valid():
            # Lưu sản phẩm
            product = serializer.save()

            # Lưu hình ảnh sản phẩm
            for image_data in images_data:
                ProductImage.objects.create(product=product, **image_data)

            # Xử lý thuộc tính và biến thể
            self._process_attributes_and_variants(
                product, attributes_data, variants_data
            )

            # Lấy thông tin chi tiết sản phẩm đã tạo
            detail_serializer = ProductDetailSerializer(product)

            return Response({
                'status': 'success',
                'message': 'Đã tạo sản phẩm thành công',
                'data': detail_serializer.data
            }, status=status.HTTP_201_CREATED)

        return Response({
            'status': 'error',
            'message': 'Không thể tạo sản phẩm',
            'errors': serializer.errors
        }, status=status.HTTP_400_BAD_REQUEST)

    def _process_attributes_and_variants(self, product, attributes_data, variants_data):
        """Xử lý thuộc tính và biến thể cho sản phẩm"""
        import json
        
        # Parse attributes_data if it's a string (JSON)
        if isinstance(attributes_data, str):
            try:
                attributes_data = json.loads(attributes_data)
            except json.JSONDecodeError:
                attributes_data = []
        
        # Parse variants_data if it's a string (JSON)
        if isinstance(variants_data, str):
            try:
                variants_data = json.loads(variants_data)
            except json.JSONDecodeError:
                variants_data = []
                
        # Ensure we have lists
        if not isinstance(attributes_data, list):
            attributes_data = []
        if not isinstance(variants_data, list):
            variants_data = []
        
        # Xử lý thuộc tính
        attribute_map = {}  # Map attribute name -> attribute object
        attribute_value_map = {}  # Map (attribute_name, value) -> attribute_value object

        for attr_data in attributes_data:
            if not isinstance(attr_data, dict):
                continue
            
            attr_name = attr_data.get('name')
            attr_type = attr_data.get('type', 'other')
            attr_values = attr_data.get('values', [])

            # Tạo hoặc lấy thuộc tính
            attribute, _ = Attribute.objects.get_or_create(
                name=attr_name,
                defaults={
                    'display_name': attr_name.title() if attr_name else '',
                    'attribute_type': attr_type
                }
            )
            attribute_map[attr_name] = attribute

            # Tạo các giá trị thuộc tính
            for value_data in attr_values:
                if not isinstance(value_data, dict):
                    continue
                
                value = value_data.get('value')
                display = value_data.get('display', value)
                color_code = value_data.get('color_code') if attr_type == 'color' else None

                # Tạo hoặc lấy giá trị thuộc tính
                attr_value, _ = AttributeValue.objects.get_or_create(
                    attribute=attribute,
                    value=value,
                    defaults={
                        'display_value': display,
                        'color_code': color_code
                    }
                )
                attribute_value_map[(attr_name, value)] = attr_value

        # Xử lý biến thể
        for variant_data in variants_data:
            if not isinstance(variant_data, dict):
                continue
            
            sku = variant_data.get('sku', f"{product.slug}-{len(variants_data)}")
            price = variant_data.get('price', product.price)
            sale_price = variant_data.get('sale_price', product.sale_price)
            stock = variant_data.get('stock', 0)
            image_url = variant_data.get('image_url')

        # Tạo biến thể
            variant = ProductVariant.objects.create(
                product=product,
                sku=sku,
                price=price,
                sale_price=sale_price,
                stock=stock,
                image_url=image_url
            )

            # Gắn các giá trị thuộc tính cho biến thể
            variant_attributes = variant_data.get('attributes', {})
            for attr_name, attr_value in variant_attributes.items():
                if attr_name in attribute_map and (attr_name, attr_value) in attribute_value_map:
                    VariantAttributeValue.objects.create(
                        variant=variant,
                        attribute_value=attribute_value_map[(attr_name, attr_value)]
                    )


class ProductDetailView(APIView):
    """API để quản lý một sản phẩm cụ thể"""
    permission_classes = [IsShopOwner]
    parser_classes = (MultiPartParser, FormParser)

    def get(self, request, product_id):
        """Lấy thông tin chi tiết của một sản phẩm"""
        product = get_object_or_404(Product, id=product_id)

        # Kiểm tra quyền sở hữu cửa hàng
        if product.shop.owner != request.user:
            return Response({
                'status': 'error',
                'message': 'Bạn không có quyền truy cập sản phẩm này'
            }, status=status.HTTP_403_FORBIDDEN)

        serializer = ProductDetailSerializer(product)

        return Response({
            'status': 'success',
            'message': 'Đã lấy thông tin chi tiết sản phẩm',
            'data': serializer.data
        }, status=status.HTTP_200_OK)

    @transaction.atomic
    def put(self, request, product_id):
        """Cập nhật thông tin sản phẩm"""
        product = get_object_or_404(Product, id=product_id)

        # Kiểm tra quyền sở hữu cửa hàng
        if product.shop.owner != request.user:
            return Response({
                'status': 'error',
                'message': 'Bạn không có quyền cập nhật sản phẩm này'
            }, status=status.HTTP_403_FORBIDDEN)

        # Cập nhật thông tin cơ bản của sản phẩm
        serializer = ProductSerializer(product, data=request.data, partial=True)

        if serializer.is_valid():
            product = serializer.save()

            # Xử lý hình ảnh mới (nếu có)
            if 'images' in request.FILES:
                images = request.FILES.getlist('images')
                for index, image_file in enumerate(images):
                    upload_result = cloudinary.uploader.upload(
                        image_file,
                        folder=f"shops/{product.shop.id}/products",
                    )
                    image_url = upload_result.get('secure_url')

                    # Tạo hình ảnh mới
                    ProductImage.objects.create(
                        product=product,
                        image_url=image_url,
                        is_thumbnail=False,  # Không đặt là thumbnail mặc định
                        display_order=ProductImage.objects.filter(product=product).count() + index
                    )

            # Cập nhật biến thể (nếu có)
            if 'variants' in request.data:
                self._update_variants(product, request.data.get('variants', []))

            # Lấy thông tin chi tiết sản phẩm đã cập nhật
            updated_serializer = ProductDetailSerializer(product)

            return Response({
                'status': 'success',
                'message': 'Đã cập nhật sản phẩm thành công',
                'data': updated_serializer.data
            }, status=status.HTTP_200_OK)

        return Response({
            'status': 'error',
            'message': 'Không thể cập nhật sản phẩm',
            'errors': serializer.errors
        }, status=status.HTTP_400_BAD_REQUEST)

    def delete(self, request, product_id):
        """Xóa sản phẩm"""
        product = get_object_or_404(Product, id=product_id)

        # Kiểm tra quyền sở hữu cửa hàng
        if product.shop.owner != request.user:
            return Response({
                'status': 'error',
                'message': 'Bạn không có quyền xóa sản phẩm này'
            }, status=status.HTTP_403_FORBIDDEN)

        # Kiểm tra xem sản phẩm đã được đặt hàng chưa
        # (Bạn có thể thêm logic kiểm tra đơn hàng ở đây)

        # Lưu tên sản phẩm để trả về trong phản hồi
        product_name = product.name

        # Xóa sản phẩm và tất cả dữ liệu liên quan (variants, images, etc.)
        product.delete()

        return Response({
            'status': 'success',
            'message': f'Sản phẩm "{product_name}" đã được xóa thành công'
        }, status=status.HTTP_200_OK)

    def _update_variants(self, product, variants_data):
        """Cập nhật các biến thể của sản phẩm"""
        for variant_data in variants_data:
            variant_id = variant_data.get('id')

            if variant_id:
                # Cập nhật biến thể hiện có
                try:
                    variant = ProductVariant.objects.get(id=variant_id, product=product)
                    # Cập nhật các trường
                    if 'price' in variant_data:
                        variant.price = variant_data['price']
                    if 'sale_price' in variant_data:
                        variant.sale_price = variant_data['sale_price']
                    if 'stock' in variant_data:
                        variant.stock = variant_data['stock']
                    if 'image_url' in variant_data:
                        variant.image_url = variant_data['image_url']

                    variant.save()
                except ProductVariant.DoesNotExist:
                    # Bỏ qua nếu biến thể không tồn tại
                    pass
            else:
                # Tạo biến thể mới
                sku = variant_data.get('sku',
                                       f"{product.slug}-{ProductVariant.objects.filter(product=product).count() + 1}")
                price = variant_data.get('price', product.price)
                sale_price = variant_data.get('sale_price', product.sale_price)
                stock = variant_data.get('stock', 0)
                image_url = variant_data.get('image_url')

                # Tạo biến thể mới
                ProductVariant.objects.create(
                    product=product,
                    sku=sku,
                    price=price,
                    sale_price=sale_price,
                    stock=stock,
                    image_url=image_url
                )


class ProductImageManagementView(APIView):
    """API để quản lý hình ảnh của sản phẩm"""
    permission_classes = [IsShopOwner]
    parser_classes = (MultiPartParser, FormParser)

    def post(self, request, product_id):
        """Thêm hình ảnh mới cho sản phẩm"""
        product = get_object_or_404(Product, id=product_id)

        # Kiểm tra quyền sở hữu cửa hàng
        if product.shop.owner != request.user:
            return Response({
                'status': 'error',
                'message': 'Bạn không có quyền thêm hình ảnh cho sản phẩm này'
            }, status=status.HTTP_403_FORBIDDEN)

        if 'image' not in request.FILES:
            return Response({
                'status': 'error',
                'message': 'Không có hình ảnh được cung cấp'
            }, status=status.HTTP_400_BAD_REQUEST)

        image_file = request.FILES['image']
        is_thumbnail = request.data.get('is_thumbnail', False)

        # Tải lên hình ảnh vào Cloudinary
        upload_result = cloudinary.uploader.upload(
            image_file,
            folder=f"shops/{product.shop.id}/products",
        )
        image_url = upload_result.get('secure_url')

        # Nếu đặt làm ảnh đại diện, cập nhật các ảnh khác
        if is_thumbnail:
            ProductImage.objects.filter(product=product, is_thumbnail=True).update(is_thumbnail=False)

        # Tạo bản ghi hình ảnh mới
        image = ProductImage.objects.create(
            product=product,
            image_url=image_url,
            is_thumbnail=is_thumbnail,
            display_order=ProductImage.objects.filter(product=product).count()
        )

        serializer = ProductImageSerializer(image)

        return Response({
            'status': 'success',
            'message': 'Đã thêm hình ảnh sản phẩm thành công',
            'data': serializer.data
        }, status=status.HTTP_201_CREATED)

    def delete(self, request, product_id, image_id):
        """Xóa hình ảnh sản phẩm"""
        product = get_object_or_404(Product, id=product_id)

        # Kiểm tra quyền sở hữu cửa hàng
        if product.shop.owner != request.user:
            return Response({
                'status': 'error',
                'message': 'Bạn không có quyền xóa hình ảnh của sản phẩm này'
            }, status=status.HTTP_403_FORBIDDEN)

        image = get_object_or_404(ProductImage, id=image_id, product=product)

        # Kiểm tra nếu là hình ảnh đại diện và có nhiều hơn một hình ảnh
        if image.is_thumbnail and ProductImage.objects.filter(product=product).count() > 1:
            # Đặt hình ảnh khác làm ảnh đại diện
            new_thumbnail = ProductImage.objects.filter(product=product).exclude(id=image_id).first()
            if new_thumbnail:
                new_thumbnail.is_thumbnail = True
                new_thumbnail.save()

        # Xóa hình ảnh
        image.delete()

        return Response({
            'status': 'success',
            'message': 'Đã xóa hình ảnh sản phẩm thành công'
        }, status=status.HTTP_200_OK)

    def put(self, request, product_id, image_id):
        """Cập nhật thông tin hình ảnh (đặt làm ảnh đại diện, thay đổi thứ tự hiển thị)"""
        product = get_object_or_404(Product, id=product_id)

        # Kiểm tra quyền sở hữu cửa hàng
        if product.shop.owner != request.user:
            return Response({
                'status': 'error',
                'message': 'Bạn không có quyền cập nhật hình ảnh của sản phẩm này'
            }, status=status.HTTP_403_FORBIDDEN)

        image = get_object_or_404(ProductImage, id=image_id, product=product)

        # Cập nhật thông tin
        if 'is_thumbnail' in request.data and request.data['is_thumbnail']:
            # Nếu đặt làm ảnh đại diện, cập nhật các ảnh khác
            ProductImage.objects.filter(product=product, is_thumbnail=True).update(is_thumbnail=False)
            image.is_thumbnail = True

        if 'display_order' in request.data:
            image.display_order = request.data['display_order']

        image.save()

        serializer = ProductImageSerializer(image)

        return Response({
            'status': 'success',
            'message': 'Đã cập nhật thông tin hình ảnh sản phẩm',
            'data': serializer.data
        }, status=status.HTTP_200_OK)


class ProductVariantManagementView(APIView):
    """API để quản lý biến thể sản phẩm"""
    permission_classes = [IsShopOwner]

    def post(self, request, product_id):
        """Thêm biến thể mới cho sản phẩm"""
        product = get_object_or_404(Product, id=product_id)

        # Kiểm tra quyền sở hữu cửa hàng
        if product.shop.owner != request.user:
            return Response({
                'status': 'error',
                'message': 'Bạn không có quyền thêm biến thể cho sản phẩm này'
            }, status=status.HTTP_403_FORBIDDEN)

        # Thêm ID sản phẩm vào dữ liệu
        data = request.data.copy()
        data['product'] = product_id

        # Tạo SKU tự động nếu không được cung cấp
        if 'sku' not in data or not data['sku']:
            data['sku'] = f"{product.slug}-{ProductVariant.objects.filter(product=product).count() + 1}"

        # Serializer cho biến thể
        serializer = ProductVariantSerializer(data=data)

        if serializer.is_valid():
            variant = serializer.save()

            # Xử lý các giá trị thuộc tính của biến thể
            if 'attribute_values' in data:
                for attr_value_id in data.get('attribute_values', []):
                    try:
                        attr_value = AttributeValue.objects.get(id=attr_value_id)
                        VariantAttributeValue.objects.create(
                            variant=variant,
                            attribute_value=attr_value
                        )
                    except AttributeValue.DoesNotExist:
                        # Bỏ qua nếu giá trị thuộc tính không tồn tại
                        pass

            return Response({
                'status': 'success',
                'message': 'Đã thêm biến thể sản phẩm thành công',
                'data': serializer.data
            }, status=status.HTTP_201_CREATED)

        return Response({
            'status': 'error',
            'message': 'Không thể thêm biến thể sản phẩm',
            'errors': serializer.errors
        }, status=status.HTTP_400_BAD_REQUEST)

    def put(self, request, product_id, variant_id):
        """Cập nhật biến thể sản phẩm"""
        product = get_object_or_404(Product, id=product_id)

        # Kiểm tra quyền sở hữu cửa hàng
        if product.shop.owner != request.user:
            return Response({
                'status': 'error',
                'message': 'Bạn không có quyền cập nhật biến thể của sản phẩm này'
            }, status=status.HTTP_403_FORBIDDEN)

        # Lấy biến thể cần cập nhật
        variant = get_object_or_404(ProductVariant, id=variant_id, product=product)

        # Cập nhật thông tin biến thể
        serializer = ProductVariantSerializer(variant, data=request.data, partial=True)

        if serializer.is_valid():
            variant = serializer.save()

            # Cập nhật các giá trị thuộc tính của biến thể
            if 'attribute_values' in request.data:
                # Xóa các giá trị thuộc tính hiện tại
                VariantAttributeValue.objects.filter(variant=variant).delete()

                # Thêm các giá trị thuộc tính mới
                for attr_value_id in request.data.get('attribute_values', []):
                    try:
                        attr_value = AttributeValue.objects.get(id=attr_value_id)
                        VariantAttributeValue.objects.create(
                            variant=variant,
                            attribute_value=attr_value
                        )
                    except AttributeValue.DoesNotExist:
                        # Bỏ qua nếu giá trị thuộc tính không tồn tại
                        pass

            return Response({
                'status': 'success',
                'message': 'Đã cập nhật biến thể sản phẩm thành công',
                'data': serializer.data
            }, status=status.HTTP_200_OK)

        return Response({
            'status': 'error',
            'message': 'Không thể cập nhật biến thể sản phẩm',
            'errors': serializer.errors
        }, status=status.HTTP_400_BAD_REQUEST)

    def delete(self, request, product_id, variant_id):
        """Xóa biến thể sản phẩm"""
        product = get_object_or_404(Product, id=product_id)

        # Kiểm tra quyền sở hữu cửa hàng
        if product.shop.owner != request.user:
            return Response({
                'status': 'error',
                'message': 'Bạn không có quyền xóa biến thể của sản phẩm này'
            }, status=status.HTTP_403_FORBIDDEN)

        # Lấy biến thể cần xóa
        variant = get_object_or_404(ProductVariant, id=variant_id, product=product)

        # Kiểm tra xem sản phẩm có nhiều hơn một biến thể không
        if ProductVariant.objects.filter(product=product).count() <= 1:
            return Response({
                'status': 'error',
                'message': 'Không thể xóa biến thể duy nhất của sản phẩm'
            }, status=status.HTTP_400_BAD_REQUEST)

        # Xóa biến thể
        variant.delete()

        return Response({
            'status': 'success',
            'message': 'Đã xóa biến thể sản phẩm thành công'
        }, status=status.HTTP_200_OK)

# Add these helper methods to your views module

class ShopProductStatsView(APIView):
    """API để lấy thống kê sản phẩm của cửa hàng"""
    permission_classes = [IsShopOwner]
    
    def get(self, request, shop_id):
        """Lấy thống kê sản phẩm của cửa hàng"""
        shop = get_object_or_404(Shop, id=shop_id)
        
        # Kiểm tra quyền sở hữu cửa hàng
        if shop.owner != request.user:
            return Response({
                'status': 'error',
                'message': 'Bạn không có quyền xem thống kê cửa hàng này'
            }, status=status.HTTP_403_FORBIDDEN)
        
        # Tính toán các thống kê
        total_products = Product.objects.filter(shop=shop).count()
        active_products = Product.objects.filter(shop=shop, status='active').count()
        out_of_stock_products = Product.objects.filter(shop=shop, status='out_of_stock').count()
        inactive_products = Product.objects.filter(shop=shop, status='inactive').count()
        
        # Thống kê theo danh mục
        category_stats = []
        categories = Category.objects.filter(products__shop=shop).distinct()
        for category in categories:
            category_stats.append({
                'id': category.id,
                'name': category.name,
                'count': Product.objects.filter(shop=shop, category=category).count()
            })
        
        # Tính tổng số lượng hàng tồn kho
        total_stock = Product.objects.filter(shop=shop).aggregate(total=models.Sum('stock'))['total'] or 0
        
        # Tính tổng doanh số (nếu có dữ liệu đơn hàng)
        # (Ở đây bạn có thể tích hợp với mô hình đơn hàng của bạn)
        
        return Response({
            'status': 'success',
            'message': 'Đã lấy thống kê sản phẩm của cửa hàng',
            'data': {
                'total_products': total_products,
                'active_products': active_products,
                'out_of_stock_products': out_of_stock_products,
                'inactive_products': inactive_products,
                'total_stock': total_stock,
                'category_stats': category_stats
            }
        }, status=status.HTTP_200_OK)


class ProductBulkActionView(APIView):
    """API để thực hiện hành động hàng loạt trên sản phẩm"""
    permission_classes = [IsShopOwner]
    
    def post(self, request, shop_id):
        """Thực hiện hành động hàng loạt trên sản phẩm"""
        shop = get_object_or_404(Shop, id=shop_id)
        
        # Kiểm tra quyền sở hữu cửa hàng
        if shop.owner != request.user:
            return Response({
                'status': 'error',
                'message': 'Bạn không có quyền thực hiện hành động này'
            }, status=status.HTTP_403_FORBIDDEN)
        
        action = request.data.get('action')
        product_ids = request.data.get('product_ids', [])
        
        if not product_ids:
            return Response({
                'status': 'error',
                'message': 'Không có sản phẩm nào được chọn'
            }, status=status.HTTP_400_BAD_REQUEST)
        
        # Lấy các sản phẩm thuộc cửa hàng
        products = Product.objects.filter(shop=shop, id__in=product_ids)
        
        if not products.exists():
            return Response({
                'status': 'error',
                'message': 'Không tìm thấy sản phẩm nào khớp với yêu cầu'
            }, status=status.HTTP_404_NOT_FOUND)
        
        if action == 'activate':
            # Kích hoạt sản phẩm
            products.update(status='active')
            message = f'Đã kích hoạt {products.count()} sản phẩm'
        elif action == 'deactivate':
            # Vô hiệu hóa sản phẩm
            products.update(status='inactive')
            message = f'Đã vô hiệu hóa {products.count()} sản phẩm'
        elif action == 'mark_out_of_stock':
            # Đánh dấu hết hàng
            products.update(status='out_of_stock')
            message = f'Đã đánh dấu {products.count()} sản phẩm là hết hàng'
        elif action == 'set_featured':
            # Đặt làm sản phẩm nổi bật
            products.update(featured=True)
            message = f'Đã đặt {products.count()} sản phẩm làm nổi bật'
        elif action == 'unset_featured':
            # Bỏ đặt làm sản phẩm nổi bật
            products.update(featured=False)
            message = f'Đã bỏ đặt {products.count()} sản phẩm làm nổi bật'
        elif action == 'delete':
            # Xóa sản phẩm
            count = products.count()
            products.delete()
            message = f'Đã xóa {count} sản phẩm'
        else:
            return Response({
                'status': 'error',
                'message': 'Hành động không hợp lệ'
            }, status=status.HTTP_400_BAD_REQUEST)
        
        return Response({
            'status': 'success',
            'message': message
        }, status=status.HTTP_200_OK)


# products/views.py - thêm vào file views.py hiện có

class CategoryListView(APIView):
    """API để lấy danh sách tất cả danh mục sản phẩm"""
    permission_classes = [permissions.AllowAny]
    def get(self, request):
        """Lấy danh sách tất cả danh mục"""
        # Lấy tham số truy vấn
        format_type = request.query_params.get('format', 'flat')
        status_filter = request.query_params.get('status', 'active')

        # Lọc danh mục theo trạng thái nếu được chỉ định
        if status_filter and status_filter != 'all':
            categories = Category.objects.filter(status=status_filter)
        else:
            categories = Category.objects.all()

        # Trả về danh sách phẳng hoặc cấu trúc cây tùy thuộc vào tham số format
        if format_type == 'tree':
            # Chỉ lấy danh mục gốc (không có danh mục cha)
            root_categories = categories.filter(parent=None)
            serializer = CategoryTreeSerializer(root_categories, many=True)
        else:
            serializer = CategoryListSerializer(categories, many=True)

        return Response({
            'status': 'success',
            'message': 'Đã lấy danh sách danh mục thành công',
            'data': serializer.data
        }, status=status.HTTP_200_OK)


class CategoryDetailView(APIView):
    """API để quản lý một danh mục cụ thể"""
    permission_classes = [permissions.IsAuthenticated, permissions.IsAdminUser]

    def get(self, request, category_id):
        """Lấy thông tin chi tiết của một danh mục"""
        category = get_object_or_404(Category, id=category_id)

        # Xác định xem có muốn hiển thị cả cấu trúc cây con không
        include_children = request.query_params.get('include_children', 'false').lower() == 'true'

        if include_children:
            serializer = CategoryTreeSerializer(category)
        else:
            serializer = CategoryListSerializer(category)

        # Lấy tổng số sản phẩm trong danh mục này
        product_count = Product.objects.filter(category=category).count()

        # Lấy danh mục cha (nếu có)
        parent = None
        if category.parent:
            parent = {
                'id': category.parent.id,
                'name': category.parent.name
            }

        return Response({
            'status': 'success',
            'message': 'Đã lấy thông tin danh mục thành công',
            'data': {
                **serializer.data,
                'product_count': product_count,
                'parent': parent
            }
        }, status=status.HTTP_200_OK)

    def post(self, request):
        """Tạo danh mục mới (chỉ dành cho quản trị viên)"""