from .orders import quote

STATUS_LABELS = {
    "pending": "PENDING",
    "paid": "PAID",
    "shipped": "SHIPPED",
    "cancelled": "CANCELLED",
}


def build_summary_line(order):
    q = quote(order)
    label = STATUS_LABELS[order.status]
    return f"{order.order_id} [{label}] total={q['total']:.2f}"
