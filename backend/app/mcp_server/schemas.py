from pydantic import BaseModel


class SampleDishSummary(BaseModel):
    id: str
    name: str
    price: int
    spice_level: int
    eta_minutes: int
    veg_type: str
    jain_friendly: bool


class RestaurantSummary(BaseModel):
    id: str
    name: str
    city: str
    cuisine: str
    description: str
    rating: float
    open_hours: str
    is_open: bool
    price_band: int
    distance_km: float
    travel_minutes: int
    estimated_eta_minutes: int
    matching_dish_count: int | None = None
    min_matching_price: int | None = None
    sample_matching_dishes: list[SampleDishSummary] | None = None
    security_note: str | None = None


class SearchRestaurantsOutput(BaseModel):
    city: str
    count: int
    total_matched: int = 0
    restaurants: list[RestaurantSummary]
    filter_note: str | None = None


class MenuDishItem(BaseModel):
    id: str
    restaurant_id: str
    name: str
    price: int
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    prep_minutes: int
    eta_minutes: int
    rating: float
    safe_for_user: bool
    blocked_reasons: list[str]


class GetMenuOutput(BaseModel):
    restaurant: RestaurantSummary
    dish_count: int
    filtered_unsafe_count: int
    dishes: list[MenuDishItem]


class CartItemOutput(BaseModel):
    dish_id: str
    name: str
    price: int
    quantity: int
    veg_type: str
    jain_friendly: bool
    spice_level: int
    prep_minutes: int


class CartOutput(BaseModel):
    empty: bool
    restaurant_id: str | None
    restaurant_name: str | None
    is_open: bool | None
    items: list[CartItemOutput]
    item_count: int
    subtotal: int
    delivery_fee: int
    tax: int
    total_amount: int
    eta_minutes: int | None
    warnings: list[str]


class PreviewOrderOutput(BaseModel):
    confirmation_id: str
    expires_at: str
    expires_in_seconds: int
    delivery_address: str
    requires_high_value_confirmation: bool
    exceeds_user_budget: bool
    user_budget: int
    cart: CartOutput
    next_step: str


class OrderStatusEvent(BaseModel):
    status: str
    timestamp: str | None


class OrderOutput(BaseModel):
    order_id: str
    restaurant_id: str
    restaurant_name: str
    items: list[CartItemOutput]
    subtotal: int
    delivery_fee: int
    tax: int
    total_amount: int
    eta_minutes: int | None
    delivery_address: str
    status: str
    can_cancel: bool
    status_history: list[OrderStatusEvent]
    created_at: str | None