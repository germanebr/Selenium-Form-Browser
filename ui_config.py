SPANISH_LABELS = {
    # top-level (we only show client_data here)
    "first_name": "Nombre",
    "last_name": "Apellidos",
    "email": "Correo",
    "phone": "Teléfono",
    # components
    "type": "Tipo",
    "booking_date": "Fecha de reserva",
    "supplier": "Proveedor",
    "start_date": "Fecha de inicio",
    "end_date": "Fecha de fin",
    "itinerary_details": "Detalles del itinerario",
    "commission_amount": "Comisión",
    "total_sales_amount": "Total de venta",
    "booking_reference": "Referencia",
    "car_rental_company": "Renta de autos",
    "cruise_company": "Naviera",
    "ship_name": "Nombre del barco",
    "hotel_name": "Hotel",
}

PREFERRED_ORDER = [
    "type", "booking_date", "supplier", "start_date", "end_date",
    "hotel_name", "car_rental_company", "cruise_company", "ship_name",
    "itinerary_details", "commission_amount", "total_sales_amount",
    "booking_reference"
]