from fastapi import APIRouter, Depends, HTTPException, Query
from app.auth.router import get_current_user
from app.auth.schemas import UserProfile
from app.commerce import service
from app.commerce.guardrails import CommerceError
from app.commerce.schemas import AddToCartRequest, CancelOrderRequest, PlaceOrderRequest

router = APIRouter(prefix="/api", tags=["Commerce"])


def _handle_error(err: CommerceError) -> HTTPException:
    return HTTPException(status_code=err.status_code, detail=err.to_dict())


@router.get("/restaurants")
async def api_search_restaurants(
    city: str | None = None,
    cuisine: str | None = None,
    query: str | None = None,
    max_price: int | None = Query(default=None, ge=1),
    min_rating: float | None = Query(default=None, ge=0.0, le=5.0),
    max_eta: int | None = Query(default=None, ge=5),
    min_spice: int | None = Query(default=None, ge=0, le=5),
    max_spice: int | None = Query(default=None, ge=0, le=5),
    veg_only: bool = False,
    open_only: bool = True,
    sort_by: str = Query(default="rating", pattern="^(rating|eta|price)$"),
    limit: int = Query(default=10, ge=1, le=30),
    user: UserProfile = Depends(get_current_user),
):
    return await service.search_restaurants(
        user=user,
        city=city,
        cuisine=cuisine,
        query=query,
        max_price=max_price,
        min_rating=min_rating,
        max_eta=max_eta,
        min_spice=min_spice,
        max_spice=max_spice,
        veg_only=veg_only,
        open_only=open_only,
        sort_by=sort_by,
        limit=limit,
    )


@router.get("/restaurants/{restaurant_id}/menu")
async def api_get_menu(
    restaurant_id: str,
    safe_only: bool = True,
    max_price: int | None = Query(default=None, ge=1),
    min_spice: int | None = Query(default=None, ge=0, le=5),
    max_spice: int | None = Query(default=None, ge=0, le=5),
    query: str | None = None,
    user: UserProfile = Depends(get_current_user),
):
    try:
        return await service.get_menu(
            user=user,
            restaurant_id=restaurant_id,
            safe_only=safe_only,
            max_price=max_price,
            min_spice=min_spice,
            max_spice=max_spice,
            query=query,
        )
    except CommerceError as e:
        raise _handle_error(e)


@router.get("/cart")
async def api_view_cart(user: UserProfile = Depends(get_current_user)):
    return await service.view_cart(user)


@router.post("/cart/items")
async def api_add_to_cart(
    req: AddToCartRequest,
    user: UserProfile = Depends(get_current_user),
):
    try:
        return await service.add_to_cart(
            user=user,
            dish_id=req.dish_id,
            quantity=req.quantity,
            mode=req.mode,
            replace_cart=req.replace_cart,
        )
    except CommerceError as e:
        raise _handle_error(e)


@router.delete("/cart")
async def api_clear_cart(user: UserProfile = Depends(get_current_user)):
    return await service.clear_cart(user)


@router.post("/orders/preview")
async def api_preview_order(user: UserProfile = Depends(get_current_user)):
    try:
        return await service.preview_order(user)
    except CommerceError as e:
        raise _handle_error(e)


@router.post("/orders")
async def api_place_order(
    req: PlaceOrderRequest,
    user: UserProfile = Depends(get_current_user),
):
    try:
        return await service.place_order(
            user=user,
            confirmation_id=req.confirmation_id,
            confirm_high_value=req.confirm_high_value,
        )
    except CommerceError as e:
        raise _handle_error(e)


@router.get("/orders")
async def api_list_orders(user: UserProfile = Depends(get_current_user)):
    return {"orders": await service.list_orders(user)}


@router.get("/orders/{order_id}")
async def api_track_order(
    order_id: str,
    user: UserProfile = Depends(get_current_user),
):
    try:
        return await service.track_order(user, order_id)
    except CommerceError as e:
        raise _handle_error(e)


@router.post("/orders/{order_id}/cancel")
async def api_cancel_order(
    order_id: str,
    req: CancelOrderRequest | None = None,
    user: UserProfile = Depends(get_current_user),
):
    try:
        return await service.cancel_order(user, order_id, reason=req.reason if req else None)
    except CommerceError as e:
        raise _handle_error(e)