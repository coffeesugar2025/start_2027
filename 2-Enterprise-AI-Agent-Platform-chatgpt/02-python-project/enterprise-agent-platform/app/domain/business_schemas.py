from datetime import datetime
from pydantic import BaseModel, Field, ConfigDict

class InventoryUpsert(BaseModel):
    sku: str = Field(min_length=1, max_length=100)
    name: str = Field(min_length=1, max_length=200)
    available_quantity: int = Field(ge=0, le=10_000_000)

class InventoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    sku: str
    name: str
    available_quantity: int
    reserved_quantity: int

class OrderCreate(BaseModel):
    customer_ref: str = Field(min_length=1, max_length=120)
    sku: str = Field(min_length=1, max_length=100)
    quantity: int = Field(gt=0, le=100_000)

class OrderResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    order_number: str
    customer_ref: str
    sku: str
    quantity: int
    status: str
    created_at: datetime

class OutboxResponse(BaseModel):
    id: str
    event_type: str
    aggregate_type: str
    aggregate_id: str
    status: str
    attempts: int
