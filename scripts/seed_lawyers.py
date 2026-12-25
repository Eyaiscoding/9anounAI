"""
Seed database with realistic demo lawyer profiles
Covers major Tunisian cities and legal specialties
"""
import sys
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.database import init_database, get_session, Lawyer

def seed_demo_lawyers():
    """Create 8 realistic demo lawyer profiles"""
    
    # Initialize database
    init_database()
    db = get_session()
    
    # Check if already seeded
    existing_count = db.query(Lawyer).filter_by(is_demo=True).count()
    if existing_count > 0:
        print(f"⚠️  Database already has {existing_count} demo lawyers. Skipping seed.")
        db.close()
        return
    
    demo_lawyers = [
        {
            "full_name": "Maître Leila Ben Ahmed",
            "email": "leila.benahmed@demo.tn",
            "phone": "+216 71 234 567",
            "specialties": "Droit du Travail,Droit Social",
            "city": "Tunis",
            "address": "15 Avenue Habib Bourguiba, Tunis 1000",
            "bar_number": "DEMO-TUN-001",
            "years_experience": 12,
            "hourly_rate_tnd": 150.0,
            "verified": True,
            "is_demo": True,
            "accepting_cases": True
        },
        {
            "full_name": "Maître Mehdi Trabelsi",
            "email": "mehdi.trabelsi@demo.tn",
            "phone": "+216 71 345 678",
            "specialties": "Droit Fiscal,Droit des Sociétés",
            "city": "Tunis",
            "address": "28 Rue de la Liberté, Tunis 1002",
            "bar_number": "DEMO-TUN-002",
            "years_experience": 15,
            "hourly_rate_tnd": 180.0,
            "verified": True,
            "is_demo": True,
            "accepting_cases": True
        },
        {
            "full_name": "Maître Salma Jebali",
            "email": "salma.jebali@demo.tn",
            "phone": "+216 71 456 789",
            "specialties": "Droit des Startups,Droit Commercial",
            "city": "Ariana",
            "address": "45 Avenue de la République, Ariana 2080",
            "bar_number": "DEMO-ARI-001",
            "years_experience": 8,
            "hourly_rate_tnd": 120.0,
            "verified": True,
            "is_demo": True,
            "accepting_cases": True
        },
        {
            "full_name": "Maître Karim Hamdi",
            "email": "karim.hamdi@demo.tn",
            "phone": "+216 73 234 567",
            "specialties": "Droit Bancaire,Droit des Chèques",
            "city": "Sousse",
            "address": "12 Boulevard du 7 Novembre, Sousse 4000",
            "bar_number": "DEMO-SOU-001",
            "years_experience": 18,
            "hourly_rate_tnd": 160.0,
            "verified": True,
            "is_demo": True,
            "accepting_cases": True
        },
        {
            "full_name": "Maître Fatma Gharbi",
            "email": "fatma.gharbi@demo.tn",
            "phone": "+216 74 345 678",
            "specialties": "Droit Immobilier,Droit de la Propriété",
            "city": "Sfax",
            "address": "33 Avenue Majida Boulila, Sfax 3000",
            "bar_number": "DEMO-SFX-001",
            "years_experience": 10,
            "hourly_rate_tnd": 140.0,
            "verified": True,
            "is_demo": True,
            "accepting_cases": True
        },
        {
            "full_name": "Maître Ahmed Rebai",
            "email": "ahmed.rebai@demo.tn",
            "phone": "+216 71 567 890",
            "specialties": "Droit du Travail,Droit Pénal du Travail",
            "city": "Tunis",
            "address": "8 Rue Charles de Gaulle, Tunis 1000",
            "bar_number": "DEMO-TUN-003",
            "years_experience": 20,
            "hourly_rate_tnd": 200.0,
            "verified": True,
            "is_demo": True,
            "accepting_cases": True
        },
        {
            "full_name": "Maître Imen Khelifi",
            "email": "imen.khelifi@demo.tn",
            "phone": "+216 71 678 901",
            "specialties": "Droit Fiscal,Droit Douanier",
            "city": "Ariana",
            "address": "22 Rue du Lac Windermere, Les Berges du Lac, Tunis 1053",
            "bar_number": "DEMO-ARI-002",
            "years_experience": 9,
            "hourly_rate_tnd": 130.0,
            "verified": True,
            "is_demo": True,
            "accepting_cases": True
        },
        {
            "full_name": "Maître Nabil Mansour",
            "email": "nabil.mansour@demo.tn",
            "phone": "+216 73 456 789",
            "specialties": "Droit des Startups,Droit de la Propriété Intellectuelle",
            "city": "Sousse",
            "address": "55 Avenue Léopold Sédar Senghor, Sousse 4000",
            "bar_number": "DEMO-SOU-002",
            "years_experience": 7,
            "hourly_rate_tnd": 110.0,
            "verified": True,
            "is_demo": True,
            "accepting_cases": True
        }
    ]
    
    print("=" * 70)
    print("SEEDING DEMO LAWYER PROFILES")
    print("=" * 70)
    
    for lawyer_data in demo_lawyers:
        lawyer = Lawyer(**lawyer_data)
        db.add(lawyer)
        print(f"✓ Added: {lawyer.full_name} - {lawyer.city} - {lawyer.specialties}")
    
    db.commit()
    
    # Verify
    total_lawyers = db.query(Lawyer).count()
    demo_lawyers_count = db.query(Lawyer).filter_by(is_demo=True).count()
    
    print("=" * 70)
    print(f"✓ Successfully seeded {demo_lawyers_count} demo lawyers")
    print(f"  Total lawyers in database: {total_lawyers}")
    print("=" * 70)
    
    # Show distribution by city
    print("\nDistribution by City:")
    cities = db.query(Lawyer.city).distinct().all()
    for (city,) in cities:
        count = db.query(Lawyer).filter_by(city=city).count()
        print(f"  {city}: {count} lawyer(s)")
    
    # Show distribution by specialty
    print("\nCovered Specialties:")
    all_lawyers = db.query(Lawyer).all()
    all_specialties = set()
    for lawyer in all_lawyers:
        all_specialties.update(lawyer.specialties.split(','))
    for specialty in sorted(all_specialties):
        print(f"  - {specialty}")
    
    db.close()
    print("\n✓ Database seed complete!\n")


if __name__ == "__main__":
    seed_demo_lawyers()
