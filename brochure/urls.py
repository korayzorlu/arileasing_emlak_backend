from django.urls import path

from .views import BrochureGenerateView, SellerBrochureView

urlpatterns = [
    path("generate/", BrochureGenerateView.as_view(), name="brochure-generate"),
    path("seller/", SellerBrochureView.as_view(), name="brochure-seller"),
]
