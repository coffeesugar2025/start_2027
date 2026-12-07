from datetime import datetime, timezone
from uuid import uuid4
from sqlalchemy import update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.domain.models import InventoryItem, SalesOrder, IntegrationOutbox

class InsufficientInventory(Exception): pass
class UnknownSKU(Exception): pass


def upsert_inventory(db: Session, tenant_id: str, sku: str, name: str, quantity: int):
    item = db.query(InventoryItem).filter_by(tenant_id=tenant_id, sku=sku).with_for_update().one_or_none()
    if item is None:
        item = InventoryItem(id=str(uuid4()), tenant_id=tenant_id, sku=sku, name=name,
                             available_quantity=quantity, reserved_quantity=0)
        db.add(item)
    else:
        if quantity < item.reserved_quantity:
            raise ValueError("available quantity cannot be lower than already reserved quantity")
        item.name = name
        item.available_quantity = quantity
    db.commit(); db.refresh(item)
    return item


def create_order(db: Session, *, tenant_id: str, idempotency_key: str,
                 customer_ref: str, sku: str, quantity: int):
    existing = db.query(SalesOrder).filter_by(tenant_id=tenant_id, idempotency_key=idempotency_key).one_or_none()
    if existing:
        if (existing.customer_ref, existing.sku, existing.quantity) != (customer_ref, sku, quantity):
            raise ValueError("Idempotency-Key was already used with a different order")
        return existing, False
    item = db.query(InventoryItem).filter_by(tenant_id=tenant_id, sku=sku).one_or_none()
    if item is None:
        raise UnknownSKU(sku)
    # Conditional UPDATE prevents overselling even when concurrent requests race.
    changed = db.execute(update(InventoryItem).where(
        InventoryItem.id == item.id,
        InventoryItem.available_quantity >= quantity,
    ).values(available_quantity=InventoryItem.available_quantity - quantity,
             reserved_quantity=InventoryItem.reserved_quantity + quantity))
    if changed.rowcount != 1:
        raise InsufficientInventory(sku)
    order_id = str(uuid4())
    order = SalesOrder(id=order_id, tenant_id=tenant_id,
        order_number=f"SO-{order_id[:8].upper()}", idempotency_key=idempotency_key,
        customer_ref=customer_ref, sku=sku, quantity=quantity, status="reserved")
    event = IntegrationOutbox(id=str(uuid4()), tenant_id=tenant_id,
        aggregate_type="sales_order", aggregate_id=order_id, event_type="sales_order.created",
        payload={"order_id": order_id, "order_number": order.order_number,
                 "customer_ref": customer_ref, "sku": sku, "quantity": quantity}, status="pending")
    db.add_all([order, event])
    try:
        db.commit()
    except IntegrityError:
        # Concurrent duplicate Idempotency-Key: rollback this reservation, then
        # return the winner if its canonical payload matches.
        db.rollback()
        winner = db.query(SalesOrder).filter_by(tenant_id=tenant_id, idempotency_key=idempotency_key).one_or_none()
        if winner is None:
            raise
        if (winner.customer_ref, winner.sku, winner.quantity) != (customer_ref, sku, quantity):
            raise ValueError("Idempotency-Key was already used with a different order")
        return winner, False
    db.refresh(order)
    return order, True


def list_outbox(db: Session, tenant_id: str, limit: int = 100):
    return db.query(IntegrationOutbox).filter_by(tenant_id=tenant_id).order_by(
        IntegrationOutbox.created_at.desc()).limit(limit).all()


def mark_outbox_published(db: Session, event_id: str, tenant_id: str):
    event = db.query(IntegrationOutbox).filter_by(id=event_id, tenant_id=tenant_id).with_for_update().one_or_none()
    if event is None: return None
    if event.status != "published":
        event.status = "published"; event.attempts += 1; event.published_at = datetime.now(timezone.utc)
        db.commit(); db.refresh(event)
    return event
