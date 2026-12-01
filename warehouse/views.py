from django.db import connection
from django.db.models import Q
from django.utils import timezone
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from accounts.permissions import CanOperateStock, CanViewDashboard

from . import services, stats
from .models import STORAGE_CAPACITY, Location, Movement, Pallet, Shuttle
from .serializers import LoadSerializer, MovementSerializer, PalletSerializer, ShuttleSerializer, UnloadSerializer


@api_view(["GET"])
@permission_classes([AllowAny])
def health(request):
    """Readiness probe: unauthenticated, 200 once the database answers."""
    with connection.cursor() as cur:
        cur.execute("SELECT 1")
    return Response({"status": "ok"})


def _stock_error(exc: services.StockError):
    body = {"detail": exc.message}
    if exc.field:
        body[exc.field] = [exc.field_message or exc.message]
    return Response(body, status=exc.status)


@api_view(["GET"])
def locations(request):
    """The whole floor in one response; the UI polls this every few seconds."""
    in_stock = {p.location_id: p for p in Pallet.objects.filter(status=Pallet.Status.IN_STOCK).select_related("location", "loaded_by")}
    cells = []
    for loc in Location.objects.all():
        pallet = in_stock.get(loc.id)
        cells.append({
            "code": loc.code, "column": loc.column, "row": loc.row, "kind": loc.kind,
            "status": "transfer" if not loc.is_storage else ("occupied" if pallet else "free"),
            "pallet": PalletSerializer(pallet).data if pallet else None,
        })
    occupied = len(in_stock)
    return Response({
        "locations": cells,
        "summary": {"capacity": STORAGE_CAPACITY, "occupied": occupied, "free": STORAGE_CAPACITY - occupied},
        "server_time": timezone.now(),
    })


@api_view(["GET"])
def pallets(request):
    qs = Pallet.objects.select_related("location", "loaded_by", "unloaded_by")
    state = request.query_params.get("status", Pallet.Status.IN_STOCK)
    if state != "all":
        qs = qs.filter(status=state)
    if search := request.query_params.get("search", "").strip():
        qs = qs.filter(Q(pallet_number__icontains=search) | Q(barcode__icontains=search)
                       | Q(product_name__icontains=search) | Q(location__code__iexact=search))
    return Response(PalletSerializer(qs[:200], many=True).data)


@api_view(["POST"])
@permission_classes([CanOperateStock])
def load(request):
    data = LoadSerializer(data=request.data)
    data.is_valid(raise_exception=True)
    v = data.validated_data
    try:
        pallet = services.load_pallet(user=request.user, pallet_number=v["pallet_number"], barcode=v["barcode"],
                                      product_name=v["product_name"], quantity=v["quantity"], location_code=v["location"])
    except services.StockError as exc:
        return _stock_error(exc)
    return Response(PalletSerializer(pallet).data, status=status.HTTP_201_CREATED)


@api_view(["POST"])
@permission_classes([CanOperateStock])
def unload(request):
    data = UnloadSerializer(data=request.data)
    data.is_valid(raise_exception=True)
    v = data.validated_data
    try:
        pallet = services.unload_pallet(user=request.user, location_code=v["location"],
                                        expected_pallet_number=(v.get("pallet_number") or "").strip().upper() or None)
    except services.StockError as exc:
        return _stock_error(exc)
    return Response(PalletSerializer(pallet).data)


@api_view(["GET"])
def movements(request):
    try:
        limit = max(1, min(int(request.query_params.get("limit", 20)), 100))
    except ValueError:
        limit = 20
    qs = Movement.objects.select_related("pallet", "location")[:limit]
    return Response(MovementSerializer(qs, many=True).data)


@api_view(["GET"])
def shuttle(request):
    obj = Shuttle.objects.select_related("position").order_by("code").first()
    if obj is None:
        return Response({"detail": "No shuttle is registered. Run `manage.py seed_demo`."}, status=status.HTTP_404_NOT_FOUND)
    return Response(ShuttleSerializer(obj).data)


@api_view(["GET"])
@permission_classes([CanViewDashboard])
def dashboard(request):
    return Response(stats.dashboard())
