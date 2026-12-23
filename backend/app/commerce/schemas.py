from typing import Literal
from pydantic import BaseModel, Field

OrderStatus = Literal[
    "PLACED",
    "ACCEPTED",
    "PREPARING",
    "OUT_FOR_DELIVERY",
    "DELIVERED",
    "CANCELLED",
]


class AddToCartRequest(BaseModel): 
    dish_id: str = Field(min_length=1)
    quantity: int = Field(default=1, ge=0, le=20)
    mode: Literal["add", "set", "remove"] = "add"
    replace_cart: bool = False


class PlaceOrderRequest(BaseModel):
    confirmation_id: str = Field(min_length=1)
    confirm_high_value: bool = False


class CancelOrderRequest(BaseModel):
    reason: str | None = None