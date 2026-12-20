
from app import create_app, db
from app.models import ProtectedMaterial

app = create_app()

DEMO_TRADEMARKS = [
    {
        "label": "Adidas",
        "registered_terms": "ADIDAS, IMPOSSIBLE IS NOTHING",
        "category": "Sportswear",
        "reference_status": "DEMO",
        "description": "Demo trademark record for OCR-based screening."
    },
    {
        "label": "Coca-Cola",
        "registered_terms": "COCA-COLA, COCA COLA",
        "category": "Beverages",
        "reference_status": "DEMO",
        "description": "Demo trademark record for OCR-based screening."
    },
    {
        "label": "Apple",
        "registered_terms": "APPLE, IPHONE",
        "category": "Technology",
        "reference_status": "DEMO",
        "description": "Demo trademark record for OCR-based screening."
    }
]

with app.app_context():

    added = 0
    skipped = 0

    for item in DEMO_TRADEMARKS:

        existing = ProtectedMaterial.query.filter(
            db.func.lower(ProtectedMaterial.label) == item["label"].lower(),
            ProtectedMaterial.media_type == "trademark"
        ).first()

        if existing:
            print(f"Already exists: {item['label']}")
            skipped += 1
            continue

        trademark = ProtectedMaterial(
            label=item["label"],
            registered_terms=item["registered_terms"],
            category=item["category"],
            reference_status=item["reference_status"],
            description=item["description"],
            media_type="trademark"
        )

        db.session.add(trademark)
        added += 1

    db.session.commit()

    print("\nTrademark registration completed.")
    print(f"Added: {added}")
    print(f"Skipped: {skipped}")
